import logging

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from zerver.decorator import authenticated_json_view, zulip_login_required
from zerver.lib.response import json_success
from zerver.lib.recap import generate_recap_for_user

logger = logging.getLogger(__name__)


@authenticated_json_view
def recap_json(request: HttpRequest, user_profile, *args, **kwargss):
    try:
        data = generate_recap_for_user(user_profile)
    except Exception:
        logger.exception("Recap generation failed")
        data = {
            "total_unread": 0,
            "sections": [],
            "error": "Failed to generate recap",
        }
    return json_success(request, data)


@zulip_login_required
def recap_page(request: HttpRequest):
    user_profile = request.user
    assert request.user.is_authenticated
    return render(
        request,
        "zerver/recap.html",
        context={"user_profile": user_profile},
    )
