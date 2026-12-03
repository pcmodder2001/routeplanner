from django.conf import settings
from django.db import models
from django.db.models import UniqueConstraint
from django.db.models.functions import Lower
from django.utils import timezone
from decimal import Decimal

from .planner_day import planner_today


class EngineerSettings(models.Model):
    """Per-user start/depot location for the day."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='engineer_settings',
        null=True,
        blank=True,
    )
    start_label = models.CharField(
        max_length=200,
        blank=True,
        default='Home / Depot',
        help_text='Label for your start point',
    )
    start_location = models.CharField(
        max_length=255,
        blank=True,
        help_text='Postcode or address you start from',
    )
    start_display = models.CharField(
        max_length=255,
        blank=True,
        help_text='Resolved street / place for the start point',
    )
    start_lat = models.FloatField(null=True, blank=True)
    start_lng = models.FloatField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Engineer settings'
        verbose_name_plural = 'Engineer settings'

    def __str__(self):
        who = self.user.username if self.user_id else 'unassigned'
        return f'{who}: {self.start_location or "No start location set"}'

    @classmethod
    def for_user(cls, user):
        obj, _ = cls.objects.get_or_create(user=user)
        return obj


class Job(models.Model):
    class AppointmentType(models.TextChoices):
        AM = 'AM', 'AM (8am – 1pm)'
        PM = 'PM', 'PM (1pm – 6pm)'
        ALLDAY = 'ALLDAY', 'All day'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        DONE = 'done', 'Complete'
        MPU = 'mpu', 'MPU'
        FAILED = 'failed', 'Failed'
        SKIPPED = 'skipped', 'Skipped'

    MPU_RATE = Decimal('15.00')

    class WorkType(models.TextChoices):
        # Jumpers exist / standard managed provide
        MANAGED_INSTALL = 'managed_install', 'Managed install'
        # Jumpers required (new line provide) — higher rate
        MANAGED_INSTALL_JUMPERS = 'managed_jumpers', 'Managed install (jumpers)'
        SELF_INSTALL = 'self_install', 'Self install'
        SOGEA_REPAIR = 'sogea_repair', 'SOGEA repair'
        OGEA_REPAIR = 'ogea_repair', 'OGEA repair'
        COPPER_REPAIR = 'copper_repair', 'Copper repair'
        BROADBAND_REPAIR = 'broadband_repair', 'Broadband repair'
        MOPRD = 'moprd', 'MOPRD'

    WORK_TYPE_RATES = {
        WorkType.MANAGED_INSTALL: Decimal('22.50'),
        WorkType.MANAGED_INSTALL_JUMPERS: Decimal('42.00'),
        WorkType.SELF_INSTALL: Decimal('11.50'),
        WorkType.SOGEA_REPAIR: Decimal('30.00'),
        WorkType.OGEA_REPAIR: Decimal('30.00'),
        WorkType.COPPER_REPAIR: Decimal('30.00'),
        WorkType.BROADBAND_REPAIR: Decimal('40.00'),
        WorkType.MOPRD: Decimal('25.00'),
    }

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='jobs',
        null=True,
        blank=True,
    )
    job_date = models.DateField(
        default=planner_today,
        help_text='Planning day (rolls to tomorrow after 9pm local)',
    )
    reference = models.CharField(
        max_length=100,
        blank=True,
        help_text='Optional job / TT number',
    )
    location = models.CharField(
        max_length=255,
        help_text='Full address or just a postcode',
    )
    appointment_type = models.CharField(
        max_length=10,
        choices=AppointmentType.choices,
        default=AppointmentType.ALLDAY,
    )
    work_type = models.CharField(
        max_length=20,
        choices=WorkType.choices,
        blank=True,
        default='',
        help_text='Parsed from task description on bulk import',
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    notes = models.TextField(blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    geocode_display = models.CharField(max_length=255, blank=True)
    route_order = models.PositiveIntegerField(null=True, blank=True)
    estimated_arrival = models.TimeField(null=True, blank=True)
    leg_miles_from_previous = models.FloatField(null=True, blank=True)
    leg_minutes_from_previous = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text='Driving minutes from previous stop along roads',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['job_date', 'route_order', 'id']

    def __str__(self):
        ref = f'{self.reference} – ' if self.reference else ''
        return f'{ref}{self.location} ({self.get_appointment_type_display()})'

    @property
    def is_geocoded(self):
        return self.lat is not None and self.lng is not None

    @property
    def is_active(self):
        return self.status == self.Status.PENDING

    @property
    def appointment_short(self):
        return {
            self.AppointmentType.AM: 'AM',
            self.AppointmentType.PM: 'PM',
            self.AppointmentType.ALLDAY: 'All day',
        }.get(self.appointment_type, self.appointment_type)

    @property
    def work_type_label(self):
        if not self.work_type:
            return ''
        return self.get_work_type_display()

    @property
    def work_rate(self) -> Decimal | None:
        if not self.work_type:
            return None
        return self.WORK_TYPE_RATES.get(self.work_type)

    @property
    def work_rate_display(self) -> str:
        rate = self.work_rate
        if rate is None:
            return ''
        return f'£{rate:.2f}'

    @property
    def allows_mpu(self) -> bool:
        """MPU part-payment is only valid on repair work types."""
        return self.work_type in (
            self.WorkType.SOGEA_REPAIR,
            self.WorkType.OGEA_REPAIR,
            self.WorkType.COPPER_REPAIR,
            self.WorkType.BROADBAND_REPAIR,
        )

    @property
    def effective_rate_display(self) -> str:
        if self.status == self.Status.FAILED:
            return '£0.00'
        if self.status == self.Status.SKIPPED:
            return ''
        if self.status == self.Status.MPU:
            return f'£{self.MPU_RATE:.2f}'
        if not self.work_type:
            return ''
        return self.work_rate_display


def job_photo_upload_to(instance, filename: str) -> str:
    name = (filename or 'photo.jpg').replace('\\', '/').split('/')[-1]
    stem = name.rsplit('.', 1)[0][:40] or 'photo'
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else 'jpg'
    if ext not in {'jpg', 'jpeg', 'png', 'webp', 'gif'}:
        ext = 'jpg'
    day = instance.job.job_date.isoformat() if instance.job_id and instance.job.job_date else 'unknown'
    return f'job_photos/{day}/job_{instance.job_id}/{stem}.{ext}'


class JobPhoto(models.Model):
    """Site / completion photo attached to a job (any status)."""

    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name='photos',
    )
    image = models.ImageField(upload_to=job_photo_upload_to)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_job_photos',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'Photo {self.pk} for job {self.job_id}'


class DayRoute(models.Model):
    """Saved road geometry + totals for a planned day (per user)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='day_routes',
        null=True,
        blank=True,
    )
    job_date = models.DateField()
    geometry = models.JSONField(
        default=list,
        help_text='List of [lat, lng] points along the driving route',
    )
    total_miles = models.FloatField(default=0)
    total_minutes = models.PositiveIntegerField(default=0)
    source = models.CharField(max_length=20, blank=True, default='osrm')
    order_locked = models.BooleanField(
        default=False,
        help_text='When true, keep manual drag order instead of auto-optimising',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-job_date']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'job_date'],
                name='planner_dayroute_user_job_date_uniq',
            ),
        ]

    def __str__(self):
        who = self.user.username if self.user_id else 'unassigned'
        return f'{who} route for {self.job_date} ({self.total_miles:.1f} mi)'


class VanKitItem(models.Model):
    """Always-carry van stock checklist (superuser ordering tracker)."""

    name = models.CharField(max_length=200)
    product_code = models.CharField(
        max_length=64,
        unique=True,
        help_text='Code used when marking as ordered',
    )
    notes = models.CharField(max_length=255, blank=True)
    ordered = models.BooleanField(
        default=False,
        help_text='Green when this product has been ordered',
    )
    ordered_at = models.DateTimeField(null=True, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sort_order', 'name', 'id']

    def __str__(self):
        return f'{self.product_code} — {self.name}'

    @staticmethod
    def normalise_code(code: str) -> str:
        text = (code or '').strip().lstrip("'\"")
        return ''.join(text.split()).upper()


class ObasExchange(models.Model):
    """An exchange the engineer has had added to their OBAS card."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='obas_exchanges',
    )
    name = models.CharField(max_length=120)
    notes = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name', 'id']
        constraints = [
            UniqueConstraint(
                Lower('name'),
                'user',
                name='uniq_obas_exchange_user_name',
            ),
        ]

    def __str__(self):
        return self.name


class ContactGroup(models.Model):
    """A section on the phones page, such as CP numbers."""

    name = models.CharField(max_length=120, unique=True)
    sort_order = models.PositiveIntegerField(
        default=0,
        help_text='Lower numbers appear first on the phones page.',
    )

    class Meta:
        ordering = ['sort_order', 'name', 'id']

    def __str__(self):
        return self.name


class DirectoryContact(models.Model):
    """A shared contact number, edited in Django admin."""

    group = models.ForeignKey(
        ContactGroup,
        on_delete=models.PROTECT,
        related_name='contacts',
    )
    name = models.CharField(max_length=120)
    number = models.CharField(
        max_length=40,
        blank=True,
        help_text='Main phone number. Leave blank for an email-only contact.',
    )
    extra_numbers = models.TextField(
        blank=True,
        help_text='One extra number per line. Add a label with a bar: To close off | 0800672267',
    )
    email = models.CharField(max_length=120, blank=True)
    notes = models.TextField(
        blank=True,
        help_text='One use per line. Shown under the number.',
    )
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['sort_order', 'name', 'id']

    def __str__(self):
        return self.name


class BulkPasteLog(models.Model):
    """Archived work-pack paste text (superuser searchable history)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='bulk_pastes',
        help_text='Engineer whose route the paste was applied to',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='bulk_pastes_created',
        help_text='Account that submitted the paste',
    )
    job_date = models.DateField(
        help_text='Planner day the paste was applied to',
    )
    raw_text = models.TextField()
    search_text = models.TextField(
        blank=True,
        help_text='Lowercased refs, postcodes, addresses for search',
    )
    jobs_added = models.PositiveIntegerField(default=0)
    jobs_removed = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        when = self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else '?'
        who = self.user.username if self.user_id else '?'
        return f'Paste {when} · {who} ({self.jobs_added} added)'


class AuditLog(models.Model):
    """Append-only log of planner actions (login, jobs, routes, etc.)."""

    class Action(models.TextChoices):
        LOGIN = 'login', 'Login'
        LOGIN_FAILED = 'login_failed', 'Login failed'
        LOGOUT = 'logout', 'Logout'
        REGISTER = 'register', 'Register'
        ADD_JOB = 'add_job', 'Add job'
        DELETE_JOB = 'delete_job', 'Delete job'
        BULK_ADD = 'bulk_add', 'Bulk add jobs'
        CLEAR_ROUTE = 'clear_route', 'Clear route'
        PLAN_ROUTE = 'plan_route', 'Plan route'
        REORDER = 'reorder', 'Reorder jobs'
        UNLOCK_ORDER = 'unlock_order', 'Unlock order'
        JOB_COMPLETE = 'job_complete', 'Job complete'
        JOB_MPU = 'job_mpu', 'Job MPU'
        JOB_FAILED = 'job_failed', 'Job failed'
        JOB_SKIPPED = 'job_skipped', 'Job skipped'
        JOB_REOPENED = 'job_reopened', 'Job reopened'
        JOB_EDIT = 'job_edit', 'Job edit'
        UPDATE_APPOINTMENT = 'update_appointment', 'Update appointment'
        UPDATE_NOTES = 'update_notes', 'Update notes'
        JOB_PHOTO_ADD = 'job_photo_add', 'Job photo add'
        JOB_PHOTO_DELETE = 'job_photo_delete', 'Job photo delete'
        SETTINGS_UPDATE = 'settings_update', 'Settings update'
        VIEW_AS = 'view_as', 'View as engineer'
        STOP_VIEW_AS = 'stop_view_as', 'Stop view as'
        PASSWORD_RESET = 'password_reset', 'Password reset'
        VAN_KIT_SCAN = 'van_kit_scan', 'Van kit scan'
        VAN_KIT_TOGGLE = 'van_kit_toggle', 'Van kit toggle'
        VAN_KIT_RESET = 'van_kit_reset', 'Van kit reset ordered'

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs_as_actor',
        help_text='Signed-in user who performed the action',
    )
    subject = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs_as_subject',
        help_text='Engineer whose data was affected (e.g. view-as target)',
    )
    action = models.CharField(max_length=32, choices=Action.choices, db_index=True)
    message = models.CharField(max_length=500, blank=True)
    details = models.JSONField(default=dict, blank=True)
    job_id = models.PositiveIntegerField(null=True, blank=True)
    job_reference = models.CharField(max_length=100, blank=True)
    job_location = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=400, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        when = self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else '?'
        who = self.actor.username if self.actor_id else 'anonymous'
        return f'{when} · {who} · {self.get_action_display()}'


class LineTestCard(models.Model):
    """One help box on the line-tests page. Shared by every engineer."""

    class Group(models.TextChoices):
        TESTS = 'tests', 'Meter tests'
        JOB_TYPE = 'job_type', 'Job type'
        ON_JOB = 'on_job', 'On the job'

    SWATCHES = {
        'test-dc', 'test-ac', 'test-ir', 'test-ire', 'test-cap', 'test-res',
        'test-earth', 'test-acbal', 'test-loss', 'test-wb', 'test-psd', 'test-job',
    }

    slug = models.SlugField(max_length=40, unique=True)
    group = models.CharField(max_length=20, choices=Group.choices, default=Group.TESTS)
    swatch = models.CharField(max_length=20, default='test-job')
    button_label = models.CharField(max_length=80)
    title = models.CharField(max_length=160)
    summary = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.title

    def css_swatch(self):
        if self.swatch in self.SWATCHES:
            return self.swatch
        return 'test-job'


class LineTestFact(models.Model):
    """A labelled note inside a line-test box."""

    card = models.ForeignKey(
        LineTestCard,
        on_delete=models.CASCADE,
        related_name='facts',
    )
    label = models.CharField(max_length=80)
    body = models.TextField()
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return f'{self.card.title}: {self.label}'
