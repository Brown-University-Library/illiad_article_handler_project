import logging
import secrets

from django.core.signing import BadSignature, Signer

PROBLEM_PAGE_SALT = 'illiad_article_handler.problem_page.request_id'


def new_request_id() -> str:
    """
    Generates a seven-character ID for an article request or a direct visit to the problem page.
    Called by: views.handler(), problem_page_request_id()
    """
    return secrets.token_hex(4)[:7]


def problem_page_request_id(signed_id: object) -> str:
    """
    Recovers the ID issued by the handler, or starts a new one for a direct visit or invalid link.
    Called by: views.message()
    """
    if not isinstance(signed_id, str) or not signed_id:
        return new_request_id()
    try:
        return Signer(salt=PROBLEM_PAGE_SALT).unsign(signed_id)
    except BadSignature:
        return new_request_id()


def get_request_logger(name: str, *, request_id: str) -> logging.LoggerAdapter:
    """
    Adds the handler's request ID to each record from the named logger.
    Called by: views.handler() and its helpers
    """
    return logging.LoggerAdapter(logging.getLogger(name), {'request_id': request_id})
