from django.conf import settings
from django.http import HttpRequest, HttpResponse, HttpResponseNotFound, HttpResponseRedirect
from django.shortcuts import render

from illiad_article_handler_app.lib import message_helper
from illiad_article_handler_app.lib.illiad_helper import IlliadUserManager
from illiad_article_handler_app.lib.request_logging import get_request_logger, new_request_id, problem_page_request_id
from illiad_article_handler_app.lib.shib_handler import Shibber
from illiad_article_handler_app.lib.view_handler_helper import HandlerHelper


def handler(request: HttpRequest) -> HttpResponse:
    """
    Checks the reader's identity and ILLiad status before redirecting the browser.
    Called by: config.urls
    """
    request_id = new_request_id()
    log = get_request_logger(__name__, request_id=request_id)
    log.debug('Checking identity for an article request.')
    helper = HandlerHelper()
    user, error = Shibber().prep_shib_dct(request.META, request.get_host(), request_id=request_id)
    if error:
        log.debug('Identity check failed. Redirecting to the problem page.')
        return helper.create_problem_response(error, request_id=request_id)
    log.debug('Checking the ILLiad account.')
    error = IlliadUserManager().manage_illiad_user_check(user, request_id=request_id)
    if error == 'problem with ILLiad status':
        log.debug('ILLiad reported a blocked or disavowed account. Redirecting to the problem page.')
        return helper.create_problem_response(error, request_id=request_id)
    if error:
        log.debug('ILLiad account check did not finish. Continuing to the article form.')

    redirect_url, error = helper.create_illiad_redirect_url(request.GET.copy(), request_id=request_id)
    if error:
        log.debug('Could not build the ILLiad redirect. Redirecting to the problem page.')
        return helper.create_problem_response(error, request_id=request_id)
    log.debug('Redirecting to the ILLiad article form. Distinct query fields, ``%d``.', len(request.GET))
    return HttpResponseRedirect(redirect_url)


def message(request: HttpRequest) -> HttpResponse:
    """
    Shows the reader the problem reported by the article handler.
    Called by: config.urls
    """
    request_id = problem_page_request_id(request.GET.get('signed_request_id'))
    context = {'problem': request.GET['problem'], 'pattern_header': message_helper.grab_pattern_header(request_id=request_id)}
    return render(request, 'message.html', context)


def info(request: HttpRequest) -> HttpResponse:
    """
    Shows the information placeholder.
    Called by: config.urls
    """
    return HttpResponse(b'info response coming')


def error_check(request: HttpRequest) -> HttpResponse:
    """
    Triggers a test error when debugging is enabled.
    Called by: config.urls
    """
    if settings.DEBUG:
        raise RuntimeError('error-check triggered')
    return HttpResponseNotFound(b'<div>404 / Not Found</div>')


def version(request: HttpRequest) -> HttpResponse:
    """
    Shows the version placeholder.
    Called by: config.urls
    """
    return HttpResponse(b'version response coming')
