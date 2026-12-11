from django.conf import settings
from django.core.signing import Signer
from django.http import HttpResponseRedirect, QueryDict
from django.urls import reverse

from illiad_article_handler_app.lib.request_logging import PROBLEM_PAGE_SALT, get_request_logger


class HandlerHelper:

    def __init__( self ):
        pass

    def create_problem_response(self, err: str, *, request_id: str) -> HttpResponseRedirect:
        """
        Redirects to the local problem page with the error message and a signed copy of the log ID.
        Called by: views.handler()
        """
        signed_id = Signer(salt=PROBLEM_PAGE_SALT).sign(request_id)
        return HttpResponseRedirect(reverse('message_url', query={'problem': err, 'signed_request_id': signed_id}))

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
