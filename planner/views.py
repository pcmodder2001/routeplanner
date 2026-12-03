from datetime import date, datetime, timedelta
from decimal import Decimal
from mimetypes import guess_type
from pathlib import Path
from urllib.parse import urlencode

import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.db.models import Count, Prefetch, Q
from django.db.models.functions import Lower
from django.http import (
    FileResponse,
    Http404,
    HttpResponse,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .acting import (
    active_user,
    clear_view_as,
    list_engineers,
    set_view_as,
)
from .audit import log_audit
from .bulk_parse import (
    diff_bulk_against_route,
    extract_uk_postcode,
    find_duplicate_postcode_jobs,
    find_paste_block_for_job,
    job_postcode,
    parse_bulk_jobs,
    parse_time_slot,
    recent_postcode_visits,
    revisit_note_for_location,
)
from .earnings import daily_breakdown, summarise_jobs
from .forms import (
    AdminJobEditForm,
    AdminResetPasswordForm,
    AppointmentTypeForm,
    JobForm,
    JobNotesForm,
    JobPhotoUploadForm,
    LoginForm,
    RegisterForm,
    SettingsForm,
    VanKitBulkForm,
    VanKitItemForm,
    VanKitScanForm,
)
from .line_help import (
    line_test_detail_job,
    line_test_home,
    line_test_jobs,
    line_test_menu,
    line_test_parent,
    line_test_return_path,
)
from .geocoding import (
    address_autocomplete,
    address_lookup_enabled,
    geocode_location,
    google_geocode,
    google_maps_key,
    google_place_details,
    paf_lookup_enabled,
)
from .models import (
    AuditLog,
    BulkPasteLog,
    DayRoute,
    EngineerSettings,
    Job,
    JobPhoto,
    DirectoryContact,
    LineTestCard,
    LineTestFact,
    ObasExchange,
    VanKitItem,
)
from .obas import normalise_exchange_name, parse_exchange_lines
from .contacts import contact_groups
from .yorkshire import (
    filter_yorkshire_exchanges,
    yorkshire_areas,
    yorkshire_exchanges,
)
from .osrm import active_routing_label
from .payslip import reconcile_payslip
from .planner_day import (
    format_planner_day,
    is_rolled_to_tomorrow,
    planner_today,
    unresolved_previous_jobs,
    week_bounds,
)
from .routing import (
    PlannedStop,
    apply_manual_order,
    clear_current_route,
    google_maps_url,
    next_job_navigate_url,
    plan_current_route,
    set_job_status,
)


REMEMBER_ME_SECONDS = 60 * 60 * 24 * 90  # 90 days


def _user_job(request, pk: int) -> Job:
    return get_object_or_404(Job, pk=pk, user=active_user(request))


def _accessible_job(request, pk: int) -> Job:
    """Own job (active planner) or any job for superusers."""
    job = get_object_or_404(Job, pk=pk)
    if request.user.is_superuser:
        return job
    if job.user_id == active_user(request).id:
        return job
    raise Http404()


def _safe_redirect(request, fallback: str = 'dashboard'):
    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if next_url.startswith('/') and not next_url.startswith('//'):
        return redirect(next_url)
    return redirect(fallback)


def _superuser_required(user):
    return user.is_authenticated and user.is_superuser


@never_cache
@require_GET
def service_worker(request):
    """Serve the PWA service worker from the site root so it can control all pages."""
    path = Path(settings.BASE_DIR) / 'static' / 'js' / 'sw.js'
    if not path.is_file():
        raise Http404()
    response = FileResponse(path.open('rb'), content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    response['Cache-Control'] = 'no-cache'
    return response


@require_GET
def offline_view(request):
    """Fallback page when the phone has no signal and the page is not cached."""
    return render(request, 'planner/offline.html')


@login_required
@require_GET
def pwa_precache(request):
    """URLs the service worker should download once for offline use."""
    # Only the pages that matter with no signal.
    urls = [
        '/',
        '/offline/',
        '/phones/',
        '/line-tests/',
    ]
    for slug in (
        LineTestCard.objects.order_by('sort_order', 'id').values_list('slug', flat=True)
    ):
        urls.append(f'/line-tests/{slug}/')
    # Keep stable order and drop duplicates.
    seen = set()
    unique = []
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        unique.append(url)
    return JsonResponse({'urls': unique})


@require_http_methods(['GET', 'POST'])
def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = LoginForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = authenticate(
            request,
            username=form.cleaned_data['username'],
            password=form.cleaned_data['password'],
        )
        if user is None:
            log_audit(
                request,
                AuditLog.Action.LOGIN_FAILED,
                message=f'Failed login for “{form.cleaned_data["username"]}”',
                details={'username': form.cleaned_data['username']},
            )
            messages.error(request, 'Invalid username or password.')
        elif not user.is_active:
            log_audit(
                request,
                AuditLog.Action.LOGIN_FAILED,
                message=f'Disabled account login: {user.username}',
                actor=user,
                details={'username': user.username, 'reason': 'disabled'},
            )
            messages.error(request, 'This account is disabled.')
        else:
            login(request, user)
            clear_view_as(request)
            if form.cleaned_data.get('remember_me'):
                request.session.set_expiry(REMEMBER_ME_SECONDS)
            else:
                request.session.set_expiry(0)  # until browser closes
            EngineerSettings.for_user(user)
            log_audit(
                request,
                AuditLog.Action.LOGIN,
                message=f'{user.username} signed in',
                actor=user,
                details={'remember_me': bool(form.cleaned_data.get('remember_me'))},
            )
            next_url = request.GET.get('next') or request.POST.get('next') or '/'
            if not next_url.startswith('/'):
                next_url = '/'
            return redirect(next_url)

    return render(
        request,
        'planner/login.html',
        {
            'form': form,
            'next': request.GET.get('next', ''),
        },
    )


@require_http_methods(['GET', 'POST'])
def register_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        clear_view_as(request)
        if form.cleaned_data.get('remember_me'):
            request.session.set_expiry(REMEMBER_ME_SECONDS)
        else:
            request.session.set_expiry(0)
        EngineerSettings.for_user(user)
        log_audit(
            request,
            AuditLog.Action.REGISTER,
            message=f'Account created: {user.username}',
            actor=user,
        )
        messages.success(request, f'Welcome, {user.username} — account created.')
        return redirect('dashboard')

    return render(request, 'planner/register.html', {'form': form})


@require_POST
def logout_view(request):
    user = request.user if request.user.is_authenticated else None
    username = user.username if user else 'anonymous'
    log_audit(
        request,
        AuditLog.Action.LOGOUT,
        message=f'{username} signed out',
        actor=user,
    )
    clear_view_as(request)
    logout(request)
    messages.info(request, 'Signed out.')
    return redirect('login')


@login_required
@user_passes_test(_superuser_required)
def engineers_view(request):
    engineers = list(
        list_engineers().annotate(
            pending_count=Count('jobs', filter=Q(jobs__status=Job.Status.PENDING)),
            failed_count=Count('jobs', filter=Q(jobs__status=Job.Status.FAILED)),
            job_count=Count('jobs'),
        )
    )
    for eng in engineers:
        decided = eng.job_count - eng.pending_count
        eng.decided_count = decided
        eng.fail_rate = (
            round((eng.failed_count / decided) * 100, 1) if decided else None
        )
    return render(
        request,
        'planner/engineers.html',
        {
            'engineers': engineers,
        },
    )


@login_required
@user_passes_test(_superuser_required)
@require_POST
def view_as_user(request, user_id: int):
    other = set_view_as(request, user_id)
    if other is None:
        messages.info(request, 'Viewing your own account.')
    else:
        log_audit(
            request,
            AuditLog.Action.VIEW_AS,
            message=f'Viewing as {other.username}',
            subject=other,
        )
        messages.info(request, f'Viewing as {other.username}.')
    return redirect('dashboard')


def _logout_other_sessions(user, keep_session_key: str | None = None):
    """Drop signed-in sessions for this user so the new password is required."""
    for session in Session.objects.all():
        if keep_session_key and session.session_key == keep_session_key:
            continue
        data = session.get_decoded()
        if str(data.get('_auth_user_id')) == str(user.pk):
            session.delete()


@login_required
@user_passes_test(_superuser_required)
@require_http_methods(['GET', 'POST'])
def reset_engineer_password(request, user_id: int):
    """Superuser sets a new password for an engineer."""
    User = get_user_model()
    engineer = get_object_or_404(User, pk=user_id, is_active=True)
    form = AdminResetPasswordForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        engineer.set_password(form.cleaned_data['password1'])
        engineer.save(update_fields=['password'])
        if engineer.pk == request.user.pk:
            update_session_auth_hash(request, engineer)
        else:
            _logout_other_sessions(engineer)
        log_audit(
            request,
            AuditLog.Action.PASSWORD_RESET,
            message=f'Password reset for {engineer.username}',
            subject=engineer,
        )
        messages.success(
            request,
            f'Password updated for {engineer.username}. '
            'They will need to sign in with the new password.',
        )
        return redirect('engineers')
    return render(
        request,
        'planner/reset_password.html',
        {
            'form': form,
            'engineer': engineer,
        },
    )


@login_required
@user_passes_test(_superuser_required)
@require_POST
def stop_view_as(request):
    viewed = active_user(request)
    log_audit(
        request,
        AuditLog.Action.STOP_VIEW_AS,
        message='Stopped view-as',
        subject=viewed if viewed.pk != request.user.pk else None,
    )
    clear_view_as(request)
    messages.info(request, 'Back to your own account.')
    return redirect('dashboard')


@login_required
def dashboard(request):
    planner = active_user(request)
    day = planner_today()
    jobs = (
        Job.objects.filter(user=planner, job_date=day)
        .prefetch_related(
            Prefetch('photos', queryset=JobPhoto.objects.order_by('created_at', 'id'))
        )
        .order_by(
            'status',
            'route_order',
            'appointment_type',
            'id',
        )
    )
    pending = [j for j in jobs if j.status == Job.Status.PENDING]
    pending_ordered = sorted(
        [j for j in pending if j.route_order is not None],
        key=lambda j: j.route_order or 0,
    )
    pending_rest = [j for j in pending if j.route_order is None]
    finished = [j for j in jobs if j.status != Job.Status.PENDING]
    display_jobs = pending_ordered + pending_rest + finished

    settings = EngineerSettings.for_user(planner)
    planned = pending_ordered
    day_route = DayRoute.objects.filter(user=planner, job_date=day).first()
    earnings = summarise_jobs(jobs)
    total_miles = (
        day_route.total_miles
        if day_route
        else round(sum(j.leg_miles_from_previous or 0 for j in planned), 1)
    )
    total_minutes = (
        day_route.total_minutes
        if day_route
        else sum(j.leg_minutes_from_previous or 0 for j in planned)
    )

    map_points = []
    if settings.start_lat is not None and settings.start_lng is not None:
        map_points.append(
            {
                'order': 0,
                'label': settings.start_display
                or settings.start_location
                or settings.start_label
                or 'Start',
                'lat': settings.start_lat,
                'lng': settings.start_lng,
                'type': 'START',
                'status': 'start',
            }
        )
    # Full day on the map: planned order, then unplanned pending, then
    # finished jobs that lost route_order (older Done/Skip cleared it).
    map_jobs = sorted(
        [j for j in jobs if j.is_geocoded and j.route_order is not None],
        key=lambda j: j.route_order or 0,
    )
    map_jobs.extend(j for j in pending_rest if j.is_geocoded)
    seen = {j.id for j in map_jobs}
    map_jobs.extend(
        j
        for j in finished
        if j.is_geocoded and j.id not in seen
    )
    for job in map_jobs:
        map_points.append(
            {
                'order': job.route_order,
                'label': job.geocode_display
                or job.reference
                or job.location,
                'lat': job.lat,
                'lng': job.lng,
                'type': job.appointment_type,
                'status': job.status,
            }
        )

    stops_for_maps = []
    if settings.start_lat is not None and settings.start_lng is not None:
        stops_for_maps.append(
            PlannedStop(
                order=0,
                job=None,
                label='Start',
                appointment='START',
                lat=settings.start_lat,
                lng=settings.start_lng,
                miles_from_previous=0,
                minutes_from_previous=0,
                estimated_arrival=None,
                is_start=True,
            )
        )
    for job in map_jobs:
        stops_for_maps.append(
            PlannedStop(
                order=job.route_order or 0,
                job=job,
                label=job.location,
                appointment=job.appointment_type,
                lat=job.lat,
                lng=job.lng,
                miles_from_previous=job.leg_miles_from_previous or 0,
                minutes_from_previous=job.leg_minutes_from_previous or 0,
                estimated_arrival=job.estimated_arrival,
            )
        )

    route_geometry = day_route.geometry if day_route else []
    next_job, next_nav_url = next_job_navigate_url(planner)
    visit_map = recent_postcode_visits(planner)
    job_rows = [
        {
            'job': job,
            'appointment_form': AppointmentTypeForm(
                instance=job,
                prefix=f'appt-{job.pk}',
            ),
            'notes_form': JobNotesForm(
                instance=job,
                prefix=f'notes-{job.pk}',
            ),
            'revisit_note': revisit_note_for_location(
                planner,
                job.geocode_display or job.location,
                visit_map=visit_map,
            ),
        }
        for job in display_jobs
    ]

    source = day_route.source if day_route else ''
    source_label = {
        'google': 'Traffic (Google)',
        'ors': 'Road (ORS)',
        'osrm': 'Road route',
        'haversine': 'Approx',
    }.get(source, 'Ordered' if planned else '')

    context = {
        'jobs': display_jobs,
        'job_rows': job_rows,
        'settings': settings,
        'job_form': JobForm(),
        'planned_count': len(planned),
        'pending_count': len(pending),
        'total_miles': total_miles,
        'total_minutes': total_minutes,
        'map_points': map_points,
        'route_geometry': route_geometry,
        'maps_url': google_maps_url(stops_for_maps),
        'next_nav_url': next_nav_url,
        'next_job': next_job,
        'has_route': bool(planned),
        'order_locked': bool(day_route and day_route.order_locked),
        'route_source': source,
        'route_source_label': source_label,
        'routing_provider': active_routing_label(),
        'google_places_enabled': bool(google_maps_key()),
        'getaddress_enabled': paf_lookup_enabled(),
        'address_lookup_enabled': address_lookup_enabled(),
        'route_postcodes': sorted(
            {pc for j in pending if (pc := job_postcode(j))}
        ),
        'planner_day': day,
        'planner_day_label': format_planner_day(day),
        'planner_rolled': is_rolled_to_tomorrow(),
        'earnings': earnings,
    }
    return render(request, 'planner/dashboard.html', context)


@login_required
@require_GET
def places_autocomplete(request):
    query = (request.GET.get('q') or '').strip()
    token = (request.GET.get('token') or '').strip()
    if not address_lookup_enabled():
        return JsonResponse({'suggestions': [], 'enabled': False})
    suggestions = address_autocomplete(query, session_token=token)
    return JsonResponse(
        {
            'suggestions': suggestions,
            'enabled': True,
            'paf': paf_lookup_enabled(),
        }
    )


@login_required
@require_GET
def place_details(request):
    place_id = (request.GET.get('place_id') or '').strip()
    token = (request.GET.get('token') or '').strip()
    if not place_id:
        return JsonResponse({'ok': False, 'error': 'missing place_id'}, status=400)
    details = google_place_details(place_id, session_token=token)
    if not details:
        return JsonResponse({'ok': False, 'error': 'not found'}, status=404)
    return JsonResponse({'ok': True, 'place': details})


@login_required
@require_POST
def add_job(request):
    planner = active_user(request)
    form = JobForm(request.POST)
    if form.is_valid():
        job = form.save(commit=False)
        job.user = planner

        place_lat = request.POST.get('place_lat', '').strip()
        place_lng = request.POST.get('place_lng', '').strip()
        place_display = request.POST.get('place_display', '').strip()
        if place_lat and place_lng:
            try:
                job.lat = float(place_lat)
                job.lng = float(place_lng)
                job.geocode_display = (place_display or job.location)[:255]
                if place_display and google_maps_key():
                    refined = google_geocode(place_display.replace(' · ', ', '))
                    if refined and refined.get('lat') is not None:
                        job.lat = refined['lat']
                        job.lng = refined['lng']
                        job.geocode_display = refined['display'][:255]
                messages.success(request, f'Added {job.geocode_display}')
            except ValueError:
                place_lat = place_lng = ''

        if not place_lat or not place_lng:
            result = geocode_location(job.location)
            if result:
                job.lat = result['lat']
                job.lng = result['lng']
                job.geocode_display = result['display'][:255]
                messages.success(request, f'Added {result["display"]}')
            else:
                messages.warning(
                    request,
                    f'Added {job.location}, but could not geocode it yet. '
                    'Check the address/postcode.',
                )

        dup_pc, dup_jobs = find_duplicate_postcode_jobs(planner, job.location)
        if not dup_pc and job.geocode_display:
            dup_pc, dup_jobs = find_duplicate_postcode_jobs(
                planner, job.geocode_display
            )
        if dup_pc and dup_jobs:
            messages.warning(
                request,
                f'{dup_pc} job already on route.',
            )

        revisit = revisit_note_for_location(
            planner, job.geocode_display or job.location
        )
        if revisit:
            messages.info(request, f'{job_postcode(job) or "Postcode"}: {revisit}')

        job.status = Job.Status.PENDING
        job.route_order = None
        job.job_date = planner_today()
        job.save()
        DayRoute.objects.filter(user=planner, job_date=job.job_date).update(
            order_locked=False
        )
        Job.objects.filter(
            user=planner, job_date=job.job_date, status=Job.Status.PENDING
        ).update(
            route_order=None,
            estimated_arrival=None,
            leg_miles_from_previous=None,
            leg_minutes_from_previous=None,
        )
        DayRoute.objects.filter(user=planner, job_date=job.job_date).delete()
        log_audit(
            request,
            AuditLog.Action.ADD_JOB,
            message=f'Added job {job.geocode_display or job.location}',
            subject=planner,
            job=job,
            details={
                'reference': job.reference,
                'appointment_type': job.appointment_type,
                'work_type': job.work_type,
                'job_date': str(job.job_date),
            },
        )
        return redirect('dashboard')

    messages.error(request, 'Could not add job — check the form.')
    return redirect('dashboard')


def _json_body(request) -> dict:
    try:
        return json.loads(request.body.decode('utf-8') or '{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _job_payload(j: dict) -> dict:
    return {
        'reference': j.get('reference') or '',
        'appointment_type': j.get('appointment_type') or '',
        'location': j.get('location') or '',
        'jin': j.get('jin') or '',
        'postcode': j.get('postcode') or extract_uk_postcode(j.get('location') or ''),
        'work_type': j.get('work_type') or '',
        'work_type_label': j.get('work_type_label') or '',
        'rate': j.get('rate') or '',
        'revisit_note': j.get('revisit_note') or '',
    }


def _bulk_paste_search_text(raw: str, items: list) -> str:
    """Build a searchable blob from raw paste + parsed job fields."""
    bits = [raw or '']
    for item in items or []:
        if not isinstance(item, dict):
            continue
        for key in (
            'reference',
            'jin',
            'location',
            'postcode',
            'work_type_label',
            'appointment_type',
        ):
            val = str(item.get(key) or '').strip()
            if val:
                bits.append(val)
    return ' '.join(bits).lower()


def _save_bulk_paste_log(
    *,
    request,
    planner,
    day,
    raw: str,
    items: list,
    jobs_added: int,
    jobs_removed: int,
) -> BulkPasteLog | None:
    raw = (raw or '').strip()
    if not raw:
        return None
    return BulkPasteLog.objects.create(
        user=planner,
        created_by=request.user if request.user.is_authenticated else None,
        job_date=day,
        raw_text=raw,
        search_text=_bulk_paste_search_text(raw, items),
        jobs_added=jobs_added,
        jobs_removed=jobs_removed,
    )


@login_required
@require_POST
def bulk_add_preview(request):
    """Parse pasted work-pack text and diff against the current pending route."""
    planner = active_user(request)
    body = _json_body(request)
    raw = body.get('raw') or request.POST.get('raw') or ''
    parsed = parse_bulk_jobs(raw)
    diff = diff_bulk_against_route(parsed['jobs'], planner)
    return JsonResponse(
        {
            'ok': True,
            'parsed_count': parsed['count'],
            'count': len(diff['to_add']),
            'jobs': [_job_payload(j) for j in diff['to_add']],
            'to_add': [_job_payload(j) for j in diff['to_add']],
            'already_on': [
                {
                    **_job_payload(j),
                    'existing_id': j.get('existing_id'),
                    'existing_location': j.get('existing_location') or '',
                }
                for j in diff['already_on']
            ],
            'missing_from_paste': diff['missing_from_paste'],
            'postcode_warnings': diff['postcode_warnings'],
            'revisit_warnings': diff.get('revisit_warnings') or [],
            'invalid': [
                {
                    'jin': j.get('jin') or '',
                    'reference': j.get('reference') or '',
                    'errors': j.get('errors') or [],
                }
                for j in parsed['invalid']
            ],
        }
    )


@login_required
@require_POST
def bulk_add_confirm(request):
    """Create new bulk jobs, optionally remove missing ones, geocode, and plan."""
    planner = active_user(request)
    body = _json_body(request)
    items = body.get('jobs')
    if items is None:
        items = []
    if not isinstance(items, list):
        return JsonResponse({'ok': False, 'error': 'Invalid jobs list.'}, status=400)

    remove_ids_raw = body.get('remove_ids') or []
    if not isinstance(remove_ids_raw, list):
        remove_ids_raw = []
    remove_ids: list[int] = []
    for rid in remove_ids_raw:
        try:
            remove_ids.append(int(rid))
        except (TypeError, ValueError):
            continue

    if not items and not remove_ids:
        return JsonResponse(
            {'ok': False, 'error': 'Nothing to add or remove.'},
            status=400,
        )

    removed = 0
    day = planner_today()
    if remove_ids:
        qs = Job.objects.filter(
            user=planner,
            job_date=day,
            status=Job.Status.PENDING,
            id__in=remove_ids,
        )
        removed = qs.count()
        qs.delete()

    allowed = {c.value for c in Job.AppointmentType}
    created = 0
    geocode_fail = 0
    postcode_warnings: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        reference = str(item.get('reference') or '').strip()[:100]
        location = str(item.get('location') or '').strip()[:255]
        if not location:
            continue
        # Skip if this reference is already pending (race / double submit)
        if reference:
            exists = Job.objects.filter(
                user=planner,
                job_date=day,
                status=Job.Status.PENDING,
                reference__iexact=reference,
            ).exists()
            if exists:
                continue

        appt = str(item.get('appointment_type') or '').strip().upper()
        if appt not in allowed:
            appt = parse_time_slot(str(item.get('slot_raw') or appt))
        if appt not in allowed:
            appt = Job.AppointmentType.ALLDAY

        dup_pc, dup_jobs = find_duplicate_postcode_jobs(planner, location)
        if dup_pc and dup_jobs:
            postcode_warnings.append(f'{dup_pc} job already on route.')

        allowed_work = {c.value for c in Job.WorkType}
        work_type = str(item.get('work_type') or '').strip()
        if work_type not in allowed_work:
            work_type = ''

        job = Job(
            user=planner,
            reference=reference,
            location=location,
            appointment_type=appt,
            work_type=work_type,
            job_date=day,
            status=Job.Status.PENDING,
            route_order=None,
        )
        result = geocode_location(job.location)
        if result:
            job.lat = result['lat']
            job.lng = result['lng']
            job.geocode_display = result['display'][:255]
        else:
            geocode_fail += 1
        job.save()
        created += 1

    if not created and not removed:
        return JsonResponse(
            {
                'ok': False,
                'error': 'No changes made — jobs may already be on the route.',
            },
            status=400,
        )

    DayRoute.objects.filter(user=planner, job_date=day).update(order_locked=False)
    Job.objects.filter(
        user=planner, job_date=day, status=Job.Status.PENDING
    ).update(
        route_order=None,
        estimated_arrival=None,
        leg_miles_from_previous=None,
        leg_minutes_from_previous=None,
    )
    DayRoute.objects.filter(user=planner, job_date=day).delete()
    plan = plan_current_route(planner, unlock=True)

    raw = str(body.get('raw') or '')
    _save_bulk_paste_log(
        request=request,
        planner=planner,
        day=day,
        raw=raw,
        items=items,
        jobs_added=created,
        jobs_removed=removed,
    )

    log_audit(
        request,
        AuditLog.Action.BULK_ADD,
        message=(
            f'Bulk add: +{created} job{"s" if created != 1 else ""}'
            + (f', −{removed} removed' if removed else '')
        ),
        subject=planner,
        details={
            'jobs_added': created,
            'jobs_removed': removed,
            'job_date': str(day),
            'geocode_fail': geocode_fail,
        },
    )

    parts = []
    if created:
        parts.append(f'Added {created} job{"s" if created != 1 else ""}')
    if removed:
        parts.append(f'removed {removed}')
    msg = ' and '.join(parts) if parts else 'Route updated'
    if plan.job_count:
        msg += (
            f'; planned {plan.job_count} stops'
            f' ({plan.total_miles} mi'
        )
        if plan.total_minutes:
            msg += f', {plan.total_minutes} min'
        msg += ').'
    else:
        msg += '.'
    if geocode_fail:
        msg += f' {geocode_fail} could not be geocoded — check addresses.'
    messages.success(request, msg)
    for warn in postcode_warnings:
        messages.warning(request, warn)
    for warning in plan.warnings:
        messages.warning(request, warning)

    return JsonResponse(
        {
            'ok': True,
            'created': created,
            'removed': removed,
            'redirect': '/',
        }
    )

@login_required
@require_POST
def delete_job(request, pk):
    planner = active_user(request)
    job = _user_job(request, pk)
    log_audit(
        request,
        AuditLog.Action.DELETE_JOB,
        message=f'Deleted job {job.geocode_display or job.location}',
        subject=planner,
        job=job,
        details={'reference': job.reference, 'status': job.status},
    )
    job.delete()
    plan_current_route(planner, unlock=False)
    messages.info(request, 'Job removed.')
    return redirect('dashboard')


@login_required
@require_POST
def update_appointment(request, pk):
    planner = active_user(request)
    job = _user_job(request, pk)
    form = AppointmentTypeForm(
        request.POST,
        instance=job,
        prefix=f'appt-{job.pk}',
    )
    if form.is_valid():
        changed = form.has_changed()
        form.save()
        if changed and job.status == Job.Status.PENDING:
            day = job.job_date or planner_today()
            DayRoute.objects.filter(user=planner, job_date=day).update(
                order_locked=False
            )
            messages.success(
                request,
                f'Updated to {job.appointment_short}. Hit Plan best route to re-order.',
            )
            Job.objects.filter(
                user=planner, job_date=day, status=Job.Status.PENDING
            ).update(
                route_order=None,
                estimated_arrival=None,
                leg_miles_from_previous=None,
                leg_minutes_from_previous=None,
            )
            DayRoute.objects.filter(user=planner, job_date=day).delete()
            log_audit(
                request,
                AuditLog.Action.UPDATE_APPOINTMENT,
                message=f'Appointment → {job.appointment_short}',
                subject=planner,
                job=job,
                details={'appointment_type': job.appointment_type},
            )
        else:
            messages.info(request, 'Appointment unchanged.')
    else:
        messages.error(request, 'Could not update appointment type.')
    return redirect('dashboard')


@login_required
@require_POST
def update_notes(request, pk):
    job = _user_job(request, pk)
    form = JobNotesForm(
        request.POST,
        instance=job,
        prefix=f'notes-{job.pk}',
    )
    if form.is_valid():
        form.save()
        log_audit(
            request,
            AuditLog.Action.UPDATE_NOTES,
            message=f'Note updated on {job.geocode_display or job.location}',
            subject=active_user(request),
            job=job,
        )
        messages.success(request, 'Note saved.')
    else:
        messages.error(request, 'Could not save note.')
    return redirect('dashboard')


@login_required
@require_POST
def upload_job_photos(request, pk):
    """Attach photos to a job in any status (including complete)."""
    job = _accessible_job(request, pk)
    form = JobPhotoUploadForm(request.POST)
    uploads = request.FILES.getlist('photos')
    if not form.is_valid():
        messages.error(request, 'Could not upload photos.')
        return _safe_redirect(request)
    try:
        files = form.validated_files(uploads)
    except ValidationError as exc:
        messages.error(
            request,
            '; '.join(exc.messages) if getattr(exc, 'messages', None) else str(exc),
        )
        return _safe_redirect(request)

    existing = job.photos.count()
    room = max(0, 40 - existing)
    if room == 0:
        messages.error(request, 'This job already has the maximum of 40 photos.')
        return _safe_redirect(request)
    if len(files) > room:
        files = files[:room]
        messages.warning(
            request,
            f'Only {room} more photo(s) fit on this job — extras were skipped.',
        )

    created = 0
    for upload in files:
        JobPhoto.objects.create(
            job=job,
            image=upload,
            uploaded_by=request.user,
        )
        created += 1

    if created:
        log_audit(
            request,
            AuditLog.Action.JOB_PHOTO_ADD,
            message=f'Added {created} photo(s) to {job.geocode_display or job.location}',
            subject=job.user or active_user(request),
            job=job,
            details={'count': created, 'status': job.status},
        )
        messages.success(
            request,
            f'Added {created} photo{"s" if created != 1 else ""}.',
        )
    return _safe_redirect(request)


@login_required
@require_POST
def delete_job_photo(request, pk, photo_pk):
    job = _accessible_job(request, pk)
    photo = get_object_or_404(JobPhoto, pk=photo_pk, job=job)
    photo.image.delete(save=False)
    photo.delete()
    log_audit(
        request,
        AuditLog.Action.JOB_PHOTO_DELETE,
        message=f'Deleted a photo from {job.geocode_display or job.location}',
        subject=job.user or active_user(request),
        job=job,
    )
    messages.success(request, 'Photo removed.')
    return _safe_redirect(request)


@login_required
@require_GET
def job_photo_file(request, pk, photo_pk):
    """Serve a job photo only to the owner / superuser (login required)."""
    job = _accessible_job(request, pk)
    photo = get_object_or_404(JobPhoto, pk=photo_pk, job=job)
    if not photo.image:
        raise Http404()
    content_type = guess_type(photo.image.name)[0] or 'application/octet-stream'
    return FileResponse(photo.image.open('rb'), content_type=content_type)


@login_required
@require_POST
def mark_job(request, pk):
    planner = active_user(request)
    job = _user_job(request, pk)
    action = request.POST.get('action', '')
    ok, error = _apply_job_mark(request, planner, job, action)
    if not ok:
        messages.error(request, error or 'Unknown action.')
    return redirect('dashboard')


def _apply_job_mark(
    request, planner, job, action: str, *, flash: bool = True
) -> tuple[bool, str]:
    """Apply complete / mpu / fail / skip / reopen. Returns (ok, error_message)."""
    if action in ('done', 'complete'):
        set_job_status(job, Job.Status.DONE)
        log_audit(
            request,
            AuditLog.Action.JOB_COMPLETE,
            message=f'Completed {job.geocode_display or job.location}',
            subject=planner,
            job=job,
            details={'reference': job.reference, 'work_type': job.work_type},
        )
        if flash:
            messages.success(
                request, f'Completed: {job.geocode_display or job.location}'
            )
        return True, ''
    if action == 'mpu':
        if not job.allows_mpu:
            return False, 'MPU is only for repair jobs (SOGEA / OGEA / copper / broadband), not installs.'
        set_job_status(job, Job.Status.MPU)
        log_audit(
            request,
            AuditLog.Action.JOB_MPU,
            message=f'MPU {job.geocode_display or job.location} (£{Job.MPU_RATE:.2f})',
            subject=planner,
            job=job,
            details={
                'reference': job.reference,
                'work_type': job.work_type,
                'rate': str(Job.MPU_RATE),
            },
        )
        if flash:
            messages.success(
                request,
                f'MPU: {job.geocode_display or job.location} — £{Job.MPU_RATE:.2f}',
            )
        return True, ''
    if action == 'fail':
        set_job_status(job, Job.Status.FAILED)
        log_audit(
            request,
            AuditLog.Action.JOB_FAILED,
            message=f'Failed {job.geocode_display or job.location}',
            subject=planner,
            job=job,
            details={'reference': job.reference, 'work_type': job.work_type},
        )
        if flash:
            messages.info(
                request,
                f'Failed: {job.geocode_display or job.location} — £0 on earnings',
            )
        return True, ''
    if action == 'skip':
        set_job_status(job, Job.Status.SKIPPED)
        log_audit(
            request,
            AuditLog.Action.JOB_SKIPPED,
            message=f'Skipped {job.geocode_display or job.location}',
            subject=planner,
            job=job,
        )
        if flash:
            messages.info(request, f'Skipped: {job.geocode_display or job.location}')
        return True, ''
    if action == 'reopen':
        set_job_status(job, Job.Status.PENDING)
        log_audit(
            request,
            AuditLog.Action.JOB_REOPENED,
            message=f'Reopened {job.geocode_display or job.location}',
            subject=planner,
            job=job,
        )
        if flash:
            messages.info(request, 'Job reopened — re-plan if needed.')
        return True, ''
    return False, 'Unknown action.'


def _unresolved_job_payload(job: Job) -> dict:
    day_label = ''
    if job.job_date:
        day_label = (
            f'{job.job_date.strftime("%a")} {job.job_date.day} '
            f'{job.job_date.strftime("%b")}'
        )
    return {
        'id': job.pk,
        'reference': job.reference or '',
        'location': job.geocode_display or job.location,
        'job_date': job.job_date.isoformat() if job.job_date else '',
        'job_date_label': day_label,
        'work_type': job.work_type or '',
        'work_type_label': job.work_type_label or '',
        'allows_mpu': job.allows_mpu,
        'appointment': job.appointment_short,
    }


@login_required
@require_POST
def mark_previous_job(request, pk):
    """JSON mark for the previous-day closeout gate (complete / fail / mpu only)."""
    planner = active_user(request)
    job = get_object_or_404(
        Job,
        pk=pk,
        user=planner,
        status=Job.Status.PENDING,
        job_date__lt=planner_today(),
    )
    body = _json_body(request)
    action = (body.get('action') or request.POST.get('action') or '').strip().lower()
    if action in ('done', 'complete'):
        action = 'complete'
    if action not in ('complete', 'fail', 'mpu'):
        return JsonResponse(
            {'ok': False, 'error': 'Choose Complete, Fail, or MPU.'},
            status=400,
        )

    ok, error = _apply_job_mark(request, planner, job, action, flash=False)
    if not ok:
        return JsonResponse({'ok': False, 'error': error}, status=400)

    remaining_qs = unresolved_previous_jobs(planner)
    remaining = list(remaining_qs[:50])
    return JsonResponse(
        {
            'ok': True,
            'remaining_count': remaining_qs.count(),
            'remaining': [_unresolved_job_payload(j) for j in remaining],
        }
    )

@login_required
@require_POST
def reorder_jobs(request):
    planner = active_user(request)
    raw = request.POST.get('order', '')
    try:
        ids = [int(x) for x in raw.split(',') if x.strip()]
    except ValueError:
        return JsonResponse({'ok': False, 'error': 'bad order'}, status=400)

    if not ids:
        return JsonResponse({'ok': False, 'error': 'empty'}, status=400)

    owned = set(
        Job.objects.filter(user=planner, id__in=ids).values_list('id', flat=True)
    )
    ids = [i for i in ids if i in owned]
    if not ids:
        return JsonResponse({'ok': False, 'error': 'forbidden'}, status=403)

    plan = apply_manual_order(planner, ids)
    log_audit(
        request,
        AuditLog.Action.REORDER,
        message=f'Manual reorder ({len(ids)} stops)',
        subject=planner,
        details={'order': ids, 'job_count': plan.job_count},
    )
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse(
            {
                'ok': True,
                'total_miles': plan.total_miles,
                'total_minutes': plan.total_minutes,
                'count': plan.job_count,
            }
        )
    messages.success(request, 'Manual order saved and route updated.')
    return redirect('dashboard')


@login_required
@require_POST
def unlock_order(request):
    planner = active_user(request)
    DayRoute.objects.filter(user=planner, job_date=planner_today()).update(
        order_locked=False
    )
    log_audit(
        request,
        AuditLog.Action.UNLOCK_ORDER,
        message='Order unlocked',
        subject=planner,
        details={'job_date': str(planner_today())},
    )
    messages.info(request, 'Order unlocked — Plan best route to auto-optimise again.')
    return redirect('dashboard')


@login_required
@require_POST
def plan_route(request):
    planner = active_user(request)
    plan = plan_current_route(planner, unlock=True)
    for warning in plan.warnings:
        messages.warning(request, warning)
    if plan.job_count:
        drive = f'{plan.total_minutes} min' if plan.total_minutes else ''
        log_audit(
            request,
            AuditLog.Action.PLAN_ROUTE,
            message=(
                f'Planned {plan.job_count} stops, {plan.total_miles} mi'
                + (f', {drive}' if drive else '')
            ),
            subject=planner,
            details={
                'job_count': plan.job_count,
                'total_miles': plan.total_miles,
                'total_minutes': plan.total_minutes,
                'job_date': str(planner_today()),
            },
        )
        messages.success(
            request,
            f'Route planned: {plan.job_count} stops, {plan.total_miles} miles'
            + (f', {drive} driving.' if drive else '.'),
        )
    else:
        messages.error(request, 'No pending jobs to plan.')
    return redirect('dashboard')


@login_required
def settings_view(request):
    planner = active_user(request)
    settings = EngineerSettings.for_user(planner)
    if request.method == 'POST':
        form = SettingsForm(request.POST, instance=settings)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.user = planner
            obj.start_lat = None
            obj.start_lng = None
            obj.start_display = ''
            if obj.start_location.strip():
                result = geocode_location(obj.start_location)
                if result:
                    obj.start_lat = result['lat']
                    obj.start_lng = result['lng']
                    obj.start_display = result['display'][:255]
                    messages.success(
                        request,
                        f'Start point set to {obj.start_display}',
                    )
                else:
                    messages.warning(
                        request,
                        'Saved, but could not geocode the start location.',
                    )
            else:
                messages.success(request, 'Settings cleared.')
            obj.save()
            log_audit(
                request,
                AuditLog.Action.SETTINGS_UPDATE,
                message=f'Start point updated: {obj.start_display or obj.start_location or "(cleared)"}',
                subject=planner,
                details={
                    'start_label': obj.start_label,
                    'start_location': obj.start_location,
                    'start_display': obj.start_display,
                },
            )
            return redirect('settings')
    else:
        form = SettingsForm(instance=settings)

    return render(
        request,
        'planner/settings.html',
        {
            'form': form,
            'settings': settings,
            'routing_provider': active_routing_label(),
        },
    )


@login_required
@user_passes_test(_superuser_required)
def bulk_pastes(request):
    """Searchable archive of work-pack pastes."""
    q = (request.GET.get('q') or '').strip()
    pastes = BulkPasteLog.objects.select_related('user', 'created_by')
    if q:
        pastes = pastes.filter(
            Q(raw_text__icontains=q)
            | Q(search_text__icontains=q.lower())
            | Q(user__username__icontains=q)
            | Q(created_by__username__icontains=q)
        )
    pastes = pastes[:200]
    return render(
        request,
        'planner/bulk_pastes.html',
        {
            'pastes': pastes,
            'q': q,
        },
    )


@login_required
@user_passes_test(_superuser_required)
def bulk_paste_detail(request, pk: int):
    paste = get_object_or_404(
        BulkPasteLog.objects.select_related('user', 'created_by'),
        pk=pk,
    )
    return render(
        request,
        'planner/bulk_paste_detail.html',
        {'paste': paste},
    )


@login_required
@user_passes_test(_superuser_required)
def audit_logs(request):
    """Browseable audit trail for all planner actions."""
    q = (request.GET.get('q') or '').strip()
    action = (request.GET.get('action') or '').strip()
    logs = AuditLog.objects.select_related('actor', 'subject')
    if action and action in {c.value for c in AuditLog.Action}:
        logs = logs.filter(action=action)
    if q:
        logs = logs.filter(
            Q(message__icontains=q)
            | Q(job_reference__icontains=q)
            | Q(job_location__icontains=q)
            | Q(actor__username__icontains=q)
            | Q(subject__username__icontains=q)
            | Q(ip_address__icontains=q)
        )
    total = logs.count()
    logs = logs[:300]
    return render(
        request,
        'planner/audit_logs.html',
        {
            'logs': logs,
            'q': q,
            'action': action,
            'action_choices': AuditLog.Action.choices,
            'total': total,
            'shown': min(total, 300),
        },
    )


@login_required
@require_POST
def clear_route(request):
    planner = active_user(request)
    day = planner_today()
    count = Job.objects.filter(user=planner, job_date=day).count()
    clear_current_route(planner, clear_jobs=True)
    log_audit(
        request,
        AuditLog.Action.CLEAR_ROUTE,
        message=f'Cleared route ({count} job(s) removed)',
        subject=planner,
        details={'jobs_removed': count, 'job_date': str(day)},
    )
    messages.info(request, f'Route cleared ({count} job(s) removed).')
    return redirect('dashboard')


def _parse_iso_date(raw: str) -> date | None:
    raw = (raw or '').strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


@login_required
def jobs_all(request):
    """Browse jobs across days/statuses (all engineers for superusers)."""
    planner = active_user(request)
    q = (request.GET.get('q') or '').strip()
    status = (request.GET.get('status') or '').strip()
    work_type = (request.GET.get('work_type') or '').strip()
    day_from = _parse_iso_date(request.GET.get('from', ''))
    day_to = _parse_iso_date(request.GET.get('to', ''))
    engineer_id = (request.GET.get('engineer') or '').strip()

    jobs = (
        Job.objects.select_related('user')
        .prefetch_related(
            Prefetch('photos', queryset=JobPhoto.objects.order_by('created_at', 'id'))
        )
        .defer(
            'notes',
            'lat',
            'lng',
            'estimated_arrival',
            'leg_miles_from_previous',
            'leg_minutes_from_previous',
            'created_at',
        )
        .order_by('-job_date', 'status', 'route_order', 'id')
    )

    is_super = request.user.is_superuser
    engineers = []
    selected_engineer = None
    if is_super:
        engineers = list(list_engineers())
        if engineer_id.isdigit():
            selected_engineer = next(
                (u for u in engineers if u.pk == int(engineer_id)), None
            )
            if selected_engineer:
                jobs = jobs.filter(user=selected_engineer)
        # else: all engineers
    else:
        jobs = jobs.filter(user=planner)
        work_type = ''  # work-type filter is superuser-only

    if status and status in {c.value for c in Job.Status}:
        jobs = jobs.filter(status=status)
    if is_super and work_type:
        if work_type == 'none':
            jobs = jobs.filter(Q(work_type='') | Q(work_type__isnull=True))
        elif work_type in {c.value for c in Job.WorkType}:
            jobs = jobs.filter(work_type=work_type)
        else:
            work_type = ''
    if day_from:
        jobs = jobs.filter(job_date__gte=day_from)
    if day_to:
        jobs = jobs.filter(job_date__lte=day_to)
    if q:
        jobs = jobs.filter(
            Q(reference__icontains=q)
            | Q(location__icontains=q)
            | Q(geocode_display__icontains=q)
            | Q(notes__icontains=q)
            | Q(user__username__icontains=q)
        )

    total = jobs.count()
    jobs = list(jobs[:400])

    if is_super:
        counts_qs = Job.objects.all()
        if selected_engineer:
            counts_qs = counts_qs.filter(user=selected_engineer)
        if work_type == 'none':
            counts_qs = counts_qs.filter(Q(work_type='') | Q(work_type__isnull=True))
        elif work_type in {c.value for c in Job.WorkType}:
            counts_qs = counts_qs.filter(work_type=work_type)
    else:
        counts_qs = Job.objects.filter(user=planner)

    counts_raw = {
        row['status']: row['n']
        for row in counts_qs.values('status').annotate(n=Count('id'))
    }
    status_summary = [
        {'value': value, 'label': label, 'count': counts_raw.get(value, 0)}
        for value, label in Job.Status.choices
    ]

    return render(
        request,
        'planner/jobs_all.html',
        {
            'jobs': jobs,
            'q': q,
            'status': status,
            'work_type': work_type,
            'work_type_choices': Job.WorkType.choices,
            'day_from': day_from,
            'day_to': day_to,
            'status_choices': Job.Status.choices,
            'status_summary': status_summary,
            'is_super': is_super,
            'engineers': engineers,
            'selected_engineer': selected_engineer,
            'engineer_id': str(selected_engineer.pk) if selected_engineer else '',
            'total': total,
            'shown': len(jobs),
            'next_query': request.GET.urlencode(),
            'edit_form': AdminJobEditForm() if is_super else None,
        },
    )


@login_required
@require_GET
def job_detail(request, pk: int):
    """Job summary + photos for the all-jobs popup (owner or superuser)."""
    job = _accessible_job(request, pk)
    # Reload with relations used in the popup payload.
    job = get_object_or_404(
        Job.objects.select_related('user').prefetch_related(
            Prefetch('photos', queryset=JobPhoto.objects.order_by('created_at', 'id'))
        ),
        pk=job.pk,
    )
    photos = [
        {
            'id': photo.pk,
            'url': reverse('job_photo_file', args=[job.pk, photo.pk]),
            'delete_url': reverse('delete_job_photo', args=[job.pk, photo.pk]),
        }
        for photo in job.photos.all()
    ]
    has_paste = bool(job.reference and find_paste_block_for_job(job))
    rate = job.effective_rate_display or ''
    if job.status == Job.Status.FAILED and job.work_rate_display:
        rate = f'£0.00 (was {job.work_rate_display})'
    elif job.status == Job.Status.MPU:
        rate = '£15.00'
    elif job.status == Job.Status.SKIPPED:
        rate = '—'

    return JsonResponse(
        {
            'ok': True,
            'id': job.pk,
            'job_date': job.job_date.isoformat() if job.job_date else '',
            'job_date_display': (
                date_format(job.job_date, 'D j M Y') if job.job_date else ''
            ),
            'reference': job.reference or '',
            'location': job.location or '',
            'geocode_display': job.geocode_display or '',
            'address': job.geocode_display or job.location or '',
            'appointment': job.appointment_short,
            'appointment_type': job.appointment_type or '',
            'work_type': job.work_type_label or '',
            'work_type_value': job.work_type or '',
            'status': job.get_status_display(),
            'status_value': job.status,
            'rate': rate,
            'notes': job.notes or '',
            'engineer': job.user.username if job.user_id else '',
            'photos': photos,
            'photo_count': len(photos),
            'upload_url': reverse('upload_job_photos', args=[job.pk]),
            'has_paste': has_paste,
            'paste_url': reverse('job_paste_snippet', args=[job.pk]),
            'can_edit': request.user.is_superuser,
            'edit_fields_url': reverse('job_admin_fields', args=[job.pk]),
            'edit_url': reverse('job_admin_edit', args=[job.pk]),
        }
    )


@login_required
@require_GET
def job_paste_snippet(request, pk: int):
    """Return the single Jin paste block for a job (from BulkPasteLog)."""
    job = _accessible_job(request, pk)
    found = find_paste_block_for_job(job)
    if not found:
        return JsonResponse(
            {
                'ok': False,
                'error': 'No paste found for this job reference.',
                'reference': job.reference or '',
            },
            status=404,
        )
    paste_at = found.get('paste_at')
    return JsonResponse(
        {
            'ok': True,
            'reference': job.reference or '',
            'block': found['block'],
            'paste_id': found['paste_id'],
            'paste_at': paste_at.isoformat() if paste_at else '',
            'job_date': str(found['job_date']) if found.get('job_date') else '',
        }
    )


@login_required
@user_passes_test(_superuser_required)
@require_GET
def job_admin_fields(request, pk: int):
    """One job's edit values. Loaded when Edit is opened, not with the list."""
    job = get_object_or_404(
        Job.objects.only(
            'user_id',
            'job_date',
            'reference',
            'location',
            'appointment_type',
            'work_type',
            'status',
            'notes',
        ),
        pk=pk,
    )
    return JsonResponse({
        'user_id': job.user_id or '',
        'job_date': job.job_date.isoformat() if job.job_date else '',
        'reference': job.reference,
        'location': job.location,
        'appointment_type': job.appointment_type,
        'work_type': job.work_type,
        'status': job.status,
        'notes': job.notes,
    })


@login_required
@user_passes_test(_superuser_required)
@require_POST
def job_admin_edit(request, pk: int):
    """Superuser inline edit from the all-jobs page."""
    job = get_object_or_404(Job.objects.select_related('user'), pk=pk)
    form = AdminJobEditForm(request.POST, instance=job)
    next_url = request.POST.get('next') or reverse('jobs_all')
    if not next_url.startswith('/'):
        next_url = reverse('jobs_all')

    if not form.is_valid():
        for field, errors in form.errors.items():
            for err in errors:
                messages.error(request, f'{field}: {err}')
        return redirect(next_url)

    before = {
        'user_id': job.user_id,
        'job_date': str(job.job_date) if job.job_date else '',
        'reference': job.reference,
        'location': job.location,
        'appointment_type': job.appointment_type,
        'work_type': job.work_type,
        'status': job.status,
        'notes': job.notes,
    }
    old_location = job.location
    job = form.save(commit=False)

    if job.location != old_location:
        result = geocode_location(job.location)
        if result:
            job.lat = result['lat']
            job.lng = result['lng']
            job.geocode_display = result['display'][:255]
        else:
            job.lat = None
            job.lng = None
            job.geocode_display = ''
            messages.warning(
                request,
                'Saved, but could not geocode the new address.',
            )

    job.save()
    after = {
        'user_id': job.user_id,
        'job_date': str(job.job_date) if job.job_date else '',
        'reference': job.reference,
        'location': job.location,
        'appointment_type': job.appointment_type,
        'work_type': job.work_type,
        'status': job.status,
        'notes': job.notes,
    }
    changed = {k: {'from': before[k], 'to': after[k]} for k in before if before[k] != after[k]}
    log_audit(
        request,
        AuditLog.Action.JOB_EDIT,
        message=f'Edited job {job.reference or job.pk}: {job.geocode_display or job.location}',
        subject=job.user,
        job=job,
        details={'changed': changed},
    )
    messages.success(
        request,
        f'Saved {job.reference or job.pk} — {job.geocode_display or job.location}',
    )
    return redirect(next_url)


@login_required
def earnings_view(request):
    """Weekly / custom-range earnings for the active engineer."""
    planner = active_user(request)
    today = planner_today()

    range_from = _parse_iso_date(request.GET.get('from', ''))
    range_to = _parse_iso_date(request.GET.get('to', ''))
    week_offset = request.GET.get('week')

    mode = 'week'
    if range_from and range_to:
        if range_to < range_from:
            range_from, range_to = range_to, range_from
        start, end = range_from, range_to
        mode = 'range'
        week_start, week_end = week_bounds(today)
        prev_offset = -1
        next_offset = 1
        current_offset = 0
    else:
        try:
            current_offset = int(week_offset) if week_offset not in (None, '') else 0
        except ValueError:
            current_offset = 0
        week_start, week_end = week_bounds(today)
        start = week_start + timedelta(weeks=current_offset)
        end = week_end + timedelta(weeks=current_offset)
        prev_offset = current_offset - 1
        next_offset = current_offset + 1
        range_from = start
        range_to = end

    days = daily_breakdown(planner, start, end)
    totals = summarise_jobs(
        Job.objects.filter(
            user=planner,
            job_date__gte=start,
            job_date__lte=end,
        ).exclude(status=Job.Status.SKIPPED)
    )

    return render(
        request,
        'planner/earnings.html',
        {
            'mode': mode,
            'start': start,
            'end': end,
            'range_from': range_from,
            'range_to': range_to,
            'days': days,
            'totals': totals,
            'prev_offset': prev_offset,
            'next_offset': next_offset,
            'current_offset': current_offset,
            'planner_day_label': format_planner_day(today),
        },
    )


_PAYSLIP_ROW_LISTS = (
    'pay_conflicts',
    'not_in_planner',
    'missing_from_payslip',
    'adjustments',
    'warnings',
    'duplicates',
    'matched',
)


def _attach_payslip_links(request, planner, result: dict) -> None:
    """Add a jobs-search link for each compared row. Nothing is stored."""
    base = reverse('jobs_all')
    for key in _PAYSLIP_ROW_LISTS:
        for row in result.get(key) or []:
            ref = (row.get('link_ref') or '').strip()
            if not ref:
                row['href'] = ''
                continue
            params = {'q': ref}
            if request.user.is_superuser:
                params['engineer'] = str(planner.pk)
            row['href'] = f'{base}?{urlencode(params)}'


@login_required
@require_POST
def payslip_check(request):
    """Compare a pasted payslip with this engineer's jobs. Does not save."""
    planner = active_user(request)
    try:
        payload = json.loads(request.body.decode() or '{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'ok': False, 'error': 'Invalid request.'}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({'ok': False, 'error': 'Invalid request.'}, status=400)
    raw = payload.get('raw')
    if not isinstance(raw, str) or not raw.strip():
        return JsonResponse(
            {'ok': False, 'error': 'Paste the payslip first.'},
            status=400,
        )
    if len(raw) > 200_000:
        return JsonResponse(
            {'ok': False, 'error': 'That paste is too long.'},
            status=400,
        )
    jobs = list(Job.objects.filter(user=planner))
    result = reconcile_payslip(raw, jobs)
    if result.get('ok'):
        _attach_payslip_links(request, planner, result)
        return JsonResponse(result)
    return JsonResponse(result, status=400)


def _add_obas_exchanges(user, rows: list[dict]) -> tuple[list[str], int]:
    existing = {
        name.casefold()
        for name in ObasExchange.objects.filter(user=user).values_list('name', flat=True)
    }
    created: list[str] = []
    skipped = 0
    for row in rows:
        key = row['name'].casefold()
        if key in existing:
            skipped += 1
            continue
        ObasExchange.objects.create(
            user=user,
            name=row['name'],
            notes=(row.get('notes') or '')[:255],
        )
        existing.add(key)
        created.append(row['name'])
    return created, skipped


def _obas_return(request):
    params = {}
    for key in ('area', 'find', 'q'):
        value = (request.POST.get(key) or '').strip()
        if value:
            params[key] = value
    url = reverse('obas')
    if params:
        return redirect(f'{url}?{urlencode(params)}')
    return redirect('obas')


@login_required
def obas_card(request):
    """Exchanges loaded on the active engineer's OBAS card."""
    planner = active_user(request)
    q = (request.GET.get('q') or '').strip()
    area = (request.GET.get('area') or '').strip()
    find = (request.GET.get('find') or '').strip()
    items = ObasExchange.objects.filter(user=planner)
    total = items.count()
    on_card = {
        name.casefold()
        for name in items.values_list('name', flat=True)
    }
    if q:
        items = items.filter(Q(name__icontains=q) | Q(notes__icontains=q))
    items = items.order_by(Lower('name'), 'id')
    known_areas = set(yorkshire_areas())
    if area not in known_areas and area != 'all':
        area = ''
    catalogue = [
        {**row, 'on_card': row['name'].casefold() in on_card}
        for row in filter_yorkshire_exchanges(area, find)
    ]
    return render(
        request,
        'planner/obas.html',
        {
            'items': items,
            'total': total,
            'shown': items.count() if q else total,
            'q': q,
            'area': area,
            'find': find,
            'catalogue': catalogue,
            'catalogue_areas': yorkshire_areas(),
            'catalogue_total': len(yorkshire_exchanges()),
            'show_catalogue': bool(area or find),
        },
    )


@login_required
@require_POST
def obas_add(request):
    planner = active_user(request)
    name = normalise_exchange_name(request.POST.get('name') or '')
    notes = normalise_exchange_name(request.POST.get('notes') or '')[:255]
    if not name:
        messages.error(request, 'Enter an exchange name.')
        return _obas_return(request)
    if len(name) > 120:
        messages.error(request, 'That exchange name is too long.')
        return _obas_return(request)
    created, skipped = _add_obas_exchanges(
        planner,
        [{'name': name, 'notes': notes}],
    )
    if created:
        messages.success(request, f'Added {name}.')
    else:
        saved = ObasExchange.objects.filter(user=planner, name__iexact=name).first()
        messages.error(request, f'{(saved.name if saved else name)} is already on the card.')
    return _obas_return(request)


@login_required
@require_POST
def obas_bulk(request):
    planner = active_user(request)
    rows, errors = parse_exchange_lines(request.POST.get('lines') or '')
    if not rows:
        messages.error(request, 'Paste at least one exchange, one name per line.')
        return redirect('obas')
    created, skipped = _add_obas_exchanges(planner, rows)
    if created and skipped:
        word = 'exchange' if len(created) == 1 else 'exchanges'
        messages.success(
            request,
            f'Added {len(created)} {word}. {skipped} already on the card.',
        )
    elif created:
        word = 'exchange' if len(created) == 1 else 'exchanges'
        messages.success(request, f'Added {len(created)} {word}.')
    else:
        messages.info(request, 'Those exchanges are already on the card.')
    if errors:
        messages.warning(request, ' '.join(errors[:4]))
    return redirect('obas')


@login_required
@require_POST
def obas_delete(request, pk: int):
    planner = active_user(request)
    item = get_object_or_404(ObasExchange, pk=pk, user=planner)
    name = item.name
    item.delete()
    messages.success(request, f'Removed {name}.')
    q = (request.POST.get('q') or '').strip()
    url = reverse('obas')
    if q:
        url = f'{url}?{urlencode({"q": q})}'
    return redirect(url)


@login_required
def phones(request):
    """Shared contact numbers. New ones are added in Django admin."""
    q = (request.GET.get('q') or '').strip()
    contacts = DirectoryContact.objects.select_related('group').order_by(
        'group__sort_order', 'group__name', 'sort_order', 'name', 'id'
    )
    return render(
        request,
        'planner/phones.html',
        {
            'q': q,
            'contact_groups': contact_groups(contacts, q),
            'contact_total': contacts.count(),
        },
    )


@login_required
def line_tests(request):
    """Four job cards. Each one opens its own page."""
    cards = list(LineTestCard.objects.prefetch_related('facts'))
    return render(
        request,
        'planner/line_tests.html',
        {
            'line_jobs': line_test_home(cards),
            'can_edit_line_tests': request.user.is_superuser,
        },
    )


@login_required
def line_test_job(request, slug):
    """One job: its main card, then the notes and faults that belong to it."""
    cards = list(LineTestCard.objects.prefetch_related('facts'))
    menu = line_test_menu(cards, slug)
    if menu is not None:
        return render(
            request,
            'planner/line_test_menu.html',
            {
                'menu': menu,
                'can_edit_line_tests': request.user.is_superuser,
            },
        )
    job = next((item for item in line_test_jobs(cards) if item['slug'] == slug), None)
    if job is None:
        job = line_test_detail_job(cards, slug)
    if job is None:
        raise Http404
    parent = line_test_parent(slug)
    parent_card = next((card for card in cards if card.slug == parent), None) if parent else None
    return render(
        request,
        'planner/line_test_job.html',
        {
            'job': job,
            'back_url': reverse('line_test_job', args=[parent]) if parent else reverse('line_tests'),
            'back_label': parent_card.button_label if parent_card else 'All jobs',
            'can_edit_line_tests': request.user.is_superuser,
        },
    )


@login_required
@require_POST
def line_test_save(request, slug):
    """Update one help box. Only the admin account can change the shared notes."""
    if not request.user.is_superuser:
        return HttpResponseForbidden('Only an admin can edit line tests.')
    card = get_object_or_404(LineTestCard, slug=slug)
    title = (request.POST.get('title') or '').strip()
    if not title:
        return redirect(line_test_return_path((request.POST.get('return_job') or '').strip(), card.slug))
    button = (request.POST.get('button') or '').strip() or title
    card.title = title[:160]
    card.button_label = button[:80]
    card.summary = (request.POST.get('summary') or '').strip()
    card.save(update_fields=['title', 'button_label', 'summary'])

    ids = request.POST.getlist('fact_id')
    labels = request.POST.getlist('fact_label')
    bodies = request.POST.getlist('fact_body')
    keep = []
    for index, (fact_id, label, body) in enumerate(zip(ids, labels, bodies)):
        body = (body or '').strip()
        if not body:
            continue
        label = (label or '').strip() or 'Note'
        fact = None
        if str(fact_id).isdigit():
            fact = card.facts.filter(pk=int(fact_id)).first()
        if fact is None:
            fact = LineTestFact(card=card)
        fact.label = label[:80]
        fact.body = body
        fact.sort_order = (index + 1) * 10
        fact.save()
        keep.append(fact.pk)
    card.facts.exclude(pk__in=keep).delete()
    return redirect(line_test_return_path((request.POST.get('return_job') or '').strip(), card.slug))


def _van_kit_redirect(filter_key: str = 'todo'):
    if filter_key not in ('todo', 'ordered', 'all'):
        filter_key = 'todo'
    return redirect(f'{reverse("van_kit")}?filter={filter_key}')


def _parse_van_kit_bulk_line(line: str) -> tuple[str, str] | None:
    """Return (code, name) from 'CODE | Name' or 'CODE - Name'."""
    text = (line or '').strip()
    if not text or text.startswith('#'):
        return None
    for sep in ('|', '\t', ' - ', ' – '):
        if sep in text:
            left, right = text.split(sep, 1)
            code = VanKitItem.normalise_code(left)
            name = right.strip()
            if code and name:
                return code, name
            break
    parts = text.split(None, 1)
    if len(parts) == 2:
        code = VanKitItem.normalise_code(parts[0])
        name = parts[1].strip()
        if code and name:
            return code, name
    return None


def _van_kit_filtered_items(filter_key: str):
    filter_key = (filter_key or 'todo').strip().lower()
    if filter_key not in ('todo', 'ordered', 'all'):
        filter_key = 'todo'
    items = VanKitItem.objects.all()
    if filter_key == 'todo':
        items = items.filter(ordered=False)
    elif filter_key == 'ordered':
        items = items.filter(ordered=True)
    return filter_key, items


@login_required
@user_passes_test(_superuser_required)
def van_kit(request):
    filter_key, items = _van_kit_filtered_items(request.GET.get('filter'))
    all_items = VanKitItem.objects.all()
    total = all_items.count()
    ordered_count = all_items.filter(ordered=True).count()
    todo_count = total - ordered_count

    return render(
        request,
        'planner/van_kit.html',
        {
            'items': items,
            'filter_key': filter_key,
            'total_count': total,
            'ordered_count': ordered_count,
            'todo_count': todo_count,
            'scan_form': VanKitScanForm(),
        },
    )


@login_required
@user_passes_test(_superuser_required)
@require_GET
def van_kit_pdf(request):
    """Download van kit as PDF — name + product code only."""
    from io import BytesIO

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    filter_key, items = _van_kit_filtered_items(request.GET.get('filter'))
    label = {
        'todo': 'Still to order',
        'ordered': 'Ordered',
        'all': 'All items',
    }.get(filter_key, 'Van kit')

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f'Stores — {label}',
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph('Stores', styles['Heading1']),
        Paragraph(f'{label} · {items.count()} item(s)', styles['Normal']),
        Spacer(1, 8 * mm),
    ]

    rows = [['Item name', 'Code']]
    for item in items:
        rows.append([item.name or '', item.product_code or ''])

    table = Table(rows, colWidths=[120 * mm, 50 * mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                ('BACKGROUND', (0, 0), (-1, 0), colors.black),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('TEXTCOLOR', (0, 1), (-1, -1), colors.black),
                ('FONTNAME', (1, 1), (1, -1), 'Courier'),
                ('GRID', (0, 0), (-1, -1), 0.4, colors.grey),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
                ('LEFTPADDING', (0, 0), (-1, -1), 6),
                ('RIGHTPADDING', (0, 0), (-1, -1), 6),
                ('TOPPADDING', (0, 0), (-1, -1), 5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.Color(0.94, 0.94, 0.94)]),
            ]
        )
    )
    story.append(table)
    doc.build(story)

    filename = f'stores-items-{filter_key}.pdf'
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
@user_passes_test(_superuser_required)
@require_POST
def van_kit_add(request):
    filter_key = request.POST.get('filter') or 'todo'
    form = VanKitItemForm(request.POST)
    if form.is_valid():
        item = form.save()
        messages.success(request, f'Added {item.product_code} — {item.name}.')
    else:
        for err in form.errors.values():
            for msg in err:
                messages.error(request, msg)
    return _van_kit_redirect(filter_key)


@login_required
@user_passes_test(_superuser_required)
@require_POST
def van_kit_bulk_add(request):
    filter_key = request.POST.get('filter') or 'todo'
    form = VanKitBulkForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Could not read the list.')
        return _van_kit_redirect(filter_key)

    added = 0
    skipped = 0
    for line in form.cleaned_data['lines'].splitlines():
        parsed = _parse_van_kit_bulk_line(line)
        if not parsed:
            continue
        code, name = parsed
        if VanKitItem.objects.filter(product_code__iexact=code).exists():
            skipped += 1
            continue
        VanKitItem.objects.create(product_code=code, name=name)
        added += 1

    if added:
        messages.success(
            request,
            f'Added {added} item{"s" if added != 1 else ""}'
            + (f' ({skipped} already listed).' if skipped else '.'),
        )
    elif skipped:
        messages.info(request, f'Nothing new — {skipped} already on the list.')
    else:
        messages.warning(
            request,
            'No items found. Use one per line: CODE | Item name',
        )
    return _van_kit_redirect(filter_key)


@login_required
@user_passes_test(_superuser_required)
@require_POST
def van_kit_scan(request):
    filter_key = request.POST.get('filter') or 'todo'
    form = VanKitScanForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Enter a product code.')
        return _van_kit_redirect(filter_key)

    code = form.cleaned_data['product_code']
    item = VanKitItem.objects.filter(product_code__iexact=code).first()
    if not item:
        # Also try matching without requiring exact stored normalisation
        for candidate in VanKitItem.objects.all().only('id', 'product_code', 'name', 'ordered'):
            if VanKitItem.normalise_code(candidate.product_code) == code:
                item = candidate
                break
    if not item:
        messages.error(request, f'No item with code {code}.')
        return _van_kit_redirect(filter_key)

    if item.ordered:
        messages.info(request, f'{item.product_code} already marked ordered.')
    else:
        item.ordered = True
        item.ordered_at = timezone.now()
        item.save(update_fields=['ordered', 'ordered_at'])
        log_audit(
            request,
            AuditLog.Action.VAN_KIT_SCAN,
            message=f'Van kit ordered: {item.product_code} — {item.name}',
            details={'product_code': item.product_code, 'name': item.name},
        )
        messages.success(request, f'Marked {item.product_code} — {item.name}.')
    return _van_kit_redirect(filter_key)


@login_required
@user_passes_test(_superuser_required)
@require_POST
def van_kit_toggle(request, pk: int):
    filter_key = request.POST.get('filter') or 'todo'
    item = get_object_or_404(VanKitItem, pk=pk)
    item.ordered = not item.ordered
    item.ordered_at = timezone.now() if item.ordered else None
    item.save(update_fields=['ordered', 'ordered_at'])
    state = 'ordered' if item.ordered else 'still to order'
    log_audit(
        request,
        AuditLog.Action.VAN_KIT_TOGGLE,
        message=f'Van kit {item.product_code} → {state}',
        details={
            'product_code': item.product_code,
            'ordered': item.ordered,
        },
    )
    messages.info(request, f'{item.product_code} → {state}.')
    return _van_kit_redirect(filter_key)


@login_required
@user_passes_test(_superuser_required)
@require_POST
def van_kit_delete(request, pk: int):
    filter_key = request.POST.get('filter') or 'todo'
    item = get_object_or_404(VanKitItem, pk=pk)
    label = f'{item.product_code} — {item.name}'
    item.delete()
    messages.info(request, f'Removed {label}.')
    return _van_kit_redirect(filter_key)


@login_required
@user_passes_test(_superuser_required)
@require_POST
def van_kit_reset_ordered(request):
    filter_key = request.POST.get('filter') or 'todo'
    updated = VanKitItem.objects.filter(ordered=True).update(
        ordered=False,
        ordered_at=None,
    )
    log_audit(
        request,
        AuditLog.Action.VAN_KIT_RESET,
        message=f'Cleared ordered mark on {updated} van kit item(s)',
        details={'cleared': updated},
    )
    messages.info(request, f'Cleared ordered mark on {updated} item(s).')
    return _van_kit_redirect(filter_key)
