from django import template

from characters.permissions import can_edit

register = template.Library()


@register.filter
def editable_by(obj, user):
    return can_edit(user, obj)


@register.filter
def has_mine(versions):
    """Whether the signed-in person already wrote one of these definition versions."""
    return any(getattr(v, "mine", False) for v in versions or [])
