import requests
from django.conf import settings
from django.core.cache import cache

from illiad_article_handler_app.lib.request_logging import get_request_logger


def grab_pattern_header(*, request_id: str) -> str:
    """
    Retrieves the shared page header and logs whether it was cached.
    Called by: views.message()
    """
    log = get_request_logger(__name__, request_id=request_id)
    cache_key = 'pattern_header'
    header_html = cache.get( cache_key, None )
    if header_html:
        log.debug( 'pattern-header in cache' )
    else:
        log.debug( 'pattern-header not in cache' )
        r = requests.get( settings.PATTERNLIB_HEADER_URL )
        header_html = r.content.decode( 'utf8' )
        # header_html = header_html.replace( 'DYNAMIC__FEEDBACK', feedback_url )
        cache.set( cache_key, header_html, settings.PATTERNLIB_HEADER_CACHE_TIMEOUT )
    return header_html
