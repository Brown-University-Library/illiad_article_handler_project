from urllib.parse import quote_plus

from django.conf import settings
from django.http import HttpResponseRedirect, QueryDict
from django.urls import reverse

from illiad_article_handler_app.lib.request_logging import get_request_logger


class HandlerHelper:

    def __init__( self ):
        pass

    def create_problem_response( self, err ):
        """ Stores error-message to session, and returns redirect response.
            Called by views.handler() """
        assert type(err) == str
        redirect_url = f'{reverse("message_url")}?problem={quote_plus(err)}'
        rsp = HttpResponseRedirect( redirect_url )
        return rsp

    def create_illiad_redirect_url(self, params_query_dict_copy: QueryDict, *, request_id: str) -> tuple[str, str]:
        """ Creates redirect url to ILLiad.
            Called by views.handler() """
        log = get_request_logger(__name__, request_id=request_id)
        ( redirect_url, err ) = ( '', '' )
        try:
            assert type(params_query_dict_copy) is QueryDict
            encoded_qd = params_query_dict_copy.urlencode()
            redirect_url = f'{settings.ILLIAD_PUBLIC_URL_ROOT}?{encoded_qd}'
        except Exception as exc:
            err = 'problem preparing ILLiad redirect'
            log.exception('Could not prepare the article redirect. Exception type, ``%s``.', type(exc).__name__, exc_info=False)
        return ( redirect_url, err )
