from django.contrib import admin

from .models import (
    AuditLog,
    BulkPasteLog,
    DayRoute,
    EngineerSettings,
    Job,
    JobPhoto,
    ContactGroup,
    DirectoryContact,
    LineTestCard,
    LineTestFact,
    ObasExchange,
    VanKitItem,
)


class JobPhotoInline(admin.TabularInline):
    model = JobPhoto
    extra = 0
    readonly_fields = ('created_at', 'uploaded_by')
    raw_id_fields = ('uploaded_by',)


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'job_date',
        'reference',
        'location',
        'appointment_type',
        'work_type',
        'status',
        'route_order',
        'estimated_arrival',
        'leg_minutes_from_previous',
    )
    list_filter = ('user', 'job_date', 'appointment_type', 'work_type', 'status')
    search_fields = ('location', 'reference', 'notes', 'user__username')
    raw_id_fields = ('user',)
    inlines = [JobPhotoInline]


@admin.register(EngineerSettings)
class EngineerSettingsAdmin(admin.ModelAdmin):
    list_display = ('user', 'start_label', 'start_location', 'start_lat', 'start_lng')
    raw_id_fields = ('user',)


@admin.register(DayRoute)
class DayRouteAdmin(admin.ModelAdmin):
    list_display = (
        'user',
        'job_date',
        'total_miles',
        'total_minutes',
        'source',
        'order_locked',
        'updated_at',
    )
    list_filter = ('user', 'source', 'order_locked')
    raw_id_fields = ('user',)


@admin.register(VanKitItem)
class VanKitItemAdmin(admin.ModelAdmin):
    list_display = (
        'product_code',
        'name',
        'ordered',
        'ordered_at',
        'sort_order',
    )
    list_filter = ('ordered',)
    search_fields = ('product_code', 'name', 'notes')
    list_editable = ('ordered', 'sort_order')


@admin.register(ObasExchange)
class ObasExchangeAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'notes', 'created_at')
    list_filter = ('user',)
    search_fields = ('name', 'notes', 'user__username')
    raw_id_fields = ('user',)


@admin.register(ContactGroup)
class ContactGroupAdmin(admin.ModelAdmin):
    list_display = ('name', 'sort_order')
    search_fields = ('name',)
    list_editable = ('sort_order',)
    ordering = ('sort_order', 'name')


class LineTestFactInline(admin.TabularInline):
    model = LineTestFact
    extra = 0
    fields = ('label', 'body', 'sort_order')


@admin.register(LineTestCard)
class LineTestCardAdmin(admin.ModelAdmin):
    list_display = ('title', 'group', 'button_label', 'sort_order')
    list_filter = ('group',)
    search_fields = ('title', 'button_label', 'summary', 'facts__label', 'facts__body')
    list_editable = ('sort_order',)
    inlines = (LineTestFactInline,)
    ordering = ('sort_order', 'title')

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(DirectoryContact)
class DirectoryContactAdmin(admin.ModelAdmin):
    list_display = ('name', 'group', 'number', 'email', 'sort_order')
    list_filter = ('group',)
    search_fields = ('name', 'number', 'extra_numbers', 'email', 'notes')
    list_editable = ('sort_order',)
    autocomplete_fields = ('group',)
    ordering = ('group__sort_order', 'sort_order', 'name')


@admin.register(BulkPasteLog)
class BulkPasteLogAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'user',
        'created_by',
        'job_date',
        'jobs_added',
        'jobs_removed',
    )
    list_filter = ('job_date', 'user')
    search_fields = ('raw_text', 'search_text', 'user__username')
    raw_id_fields = ('user', 'created_by')
    readonly_fields = ('created_at', 'search_text')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        'created_at',
        'action',
        'actor',
        'subject',
        'message',
        'job_reference',
        'ip_address',
    )
    list_filter = ('action', 'created_at')
    search_fields = (
        'message',
        'job_reference',
        'job_location',
        'actor__username',
        'subject__username',
        'ip_address',
    )
    raw_id_fields = ('actor', 'subject')
    readonly_fields = (
        'actor',
        'subject',
        'action',
        'message',
        'details',
        'job_id',
        'job_reference',
        'job_location',
        'ip_address',
        'user_agent',
        'created_at',
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
