
import json

import requests
from django.conf import settings

from illiad_article_handler_app.lib.request_logging import get_request_logger


class IlliadUserManager:
    """ Contains helpers for delivery.views.process_request()
        TODO, refactor to newer ( value, err ) pattern. """

    def __init__(self):
        pass

    def manage_illiad_user_check(self, usr_dct: dict[str, str], *, request_id: str) -> str:
        """ Manager for illiad handling.
            - hits the new illiad-api for the status (`blocked`, `registered`, etc)
                - if new-user, runs manage_new_user() and creates proper success or failure return-dct
            Called by views.handler()...
            TODO: refactor to more modern ( value, err ) pattern.
            """
        log = get_request_logger(__name__, request_id=request_id)
        err = ''
        try:
            illiad_status_dct = self.check_illiad_status(usr_dct['eppn'].split('@')[0], request_id=request_id)
            if illiad_status_dct['response']['status_data']['blocked'] is True or illiad_status_dct['response']['status_data']['disavowed'] is True:
                err = 'problem with ILLiad status'
                return err
            elif illiad_status_dct['response']['status_data']['interpreted_new_user'] is True:
                log.debug('ILLiad reports a new account. Starting registration.')
                if not self.manage_new_user(usr_dct, request_id=request_id)['success']:
                    err = 'problem with ILLiad new-user check'
            else:
                log.debug('ILLiad account check completed. Registration is unnecessary.')
        except Exception as exc:
            err = 'problem with ILLiad new-user check'
            log.exception('Could not complete the ILLiad account check. Exception type, ``%s``.', type(exc).__name__, exc_info=False)
        return err

    def check_illiad_status(self, auth_id: str, *, request_id: str) -> dict:
        """ Hits our internal illiad-api for user's status (`blocked`, `registered`, etc).
            Called by manage_illiad_user_check() """
        log = get_request_logger(__name__, request_id=request_id)
        rspns_dct = { 'response':
            {'status_data': {'blocked': None, 'disavowed': None}} }
        url = f'{settings.ILLIAD_API_URL_ROOT}check_user/'
        params = { 'user': auth_id }
        try:
            header_dct = { 'user-agent': settings.ILLIAD_API_USER_AGENT }
            r = requests.get( url, params=params, auth=(settings.ILLIAD_API_BASIC_AUTH_USER, settings.ILLIAD_API_BASIC_AUTH_PASSWORD), headers=header_dct, verify=True, timeout=10 )
            log.debug('ILLiad account lookup HTTP status, ``%d``.', r.status_code)
            rspns_dct = json.loads( r.content )
        except Exception as exc:
            log.exception('ILLiad account lookup failed. Exception type, ``%s``.', type(exc).__name__, exc_info=False)
        return rspns_dct

    def manage_new_user(self, usr_dct: dict[str, str], *, request_id: str) -> dict[str, bool]:
        """ Manages new-user creation and response-assessment.
            Called by manage_illiad_user_check() """
        log = get_request_logger(__name__, request_id=request_id)
        success_check = self.create_new_user(usr_dct, request_id=request_id)
        if not success_check:
            log.warning('ILLiad registration did not complete.')
        return {'success': success_check}

    def create_new_user(self, usr_dct: dict[str, str], *, request_id: str) -> bool:
        """ Hits internal api to create new user.
            Called by manage_new_user() """
        log = get_request_logger(__name__, request_id=request_id)
        ( params, success_check, url ) = self.setup_create_user( usr_dct )
        try:
            r = requests.post( url, data=params, verify=True, timeout=10 )
            log.debug('ILLiad registration HTTP status, ``%d``.', r.status_code)
            result_dct = json.loads( r.content )
            result = result_dct['response']['status_data']['status'].lower()
            if result == 'registered':
                success_check = True
        except Exception as exc:
            log.exception('ILLiad registration failed. Exception type, ``%s``.', type(exc).__name__, exc_info=False)
        log.debug('ILLiad registration succeeded, ``%s``.', success_check)
        return success_check

    def setup_create_user( self, usr_dct ):
        """ Initializes vars.
            Called by create_new_user() """
        params = {
            'auth_key': settings.ILLIAD_API_KEY,
            'auth_id': usr_dct['eppn'].split('@')[0],
            'first_name': usr_dct['name_first'],
            'last_name': usr_dct['name_last'],
            'email': usr_dct['email'],
            'status': usr_dct['brown_type'],
            'phone': usr_dct['phone'],
            'department': usr_dct['department'] }
        success_check = False
        url = f'{settings.ILLIAD_API_URL_ROOT}create_user/'
        return ( params, success_check, url )

    def check_illiad_type(self, usr_dct: dict[str, str], *, request_id: str) -> None:
        """ Hits api to update patron-type if needed ('Undergrad', 'Staff', etc).
            Called by delivery.views.process_request() """
        log = get_request_logger(__name__, request_id=request_id)
        username = usr_dct['eppn'].split('@')[0]
        brown_type = usr_dct['brown_type']
        url = f'{settings.ILLIAD_API_URL_ROOT}update_status/'
        params = { 'auth_key': settings.ILLIAD_API_KEY, 'user':username, 'requested_status': brown_type }
        try:
            r = requests.post( url, data=params, verify=True, timeout=10 )
            log.debug('ILLiad account type update HTTP status, ``%d``.', r.status_code)
        except Exception as exc:
            log.exception('ILLiad account type update failed. Exception type, ``%s``.', type(exc).__name__, exc_info=False)

    ## end class IlliadHelper()
