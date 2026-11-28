from django import template

from planner.line_help import LINE_TEST_DETAILS, detail_link_map, format_flow_html

register = template.Library()


@register.filter
def flow_notes(value, slug=''):
    return format_flow_html(value, detail_link_map(slug))


@register.filter
def has_fault_pages(slug):
    return any(spec['parent'] == slug for spec in LINE_TEST_DETAILS)
