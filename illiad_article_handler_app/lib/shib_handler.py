from django.conf import settings

from illiad_article_handler_app.lib.request_logging import get_request_logger


class Shibber:

    def __init__( self ):
        pass

    def prep_shib_dct(self, request_meta_dct: dict, host: str, *, request_id: str) -> tuple[dict[str, str], str]:
        """ Returns dct from shib-info.
            Called by views.handler() """
        log = get_request_logger(__name__, request_id=request_id)
        ( user_dct, err ) = ( {}, '' )
        cleaned_meta_dct, err = self.clean_meta_dct(request_meta_dct, host, request_id=request_id)
        if err:
            return ( user_dct, err )
        shib_dct, err = self.validate_shib_dct(cleaned_meta_dct, request_id=request_id)
        if err:
            return ( user_dct, err )
        user_dct = self.make_user_dct( shib_dct )
        log.debug('Required identity fields are present.')
        return ( user_dct, err )

    def clean_meta_dct(self, request_meta_dct: dict, host: str, *, request_id: str) -> tuple[dict, str]:
        """ Returns dct from shib-info.
            Called by prep_shib_dct() """
        log = get_request_logger(__name__, request_id=request_id)
        ( cleaned_meta_dct, err ) = ( {}, '' )
        try:
            assert type(request_meta_dct) == dict
            assert type(host) == str
            if host == '127.0.0.1' or host == '127.0.0.1:8000' or host == 'testserver':
                cleaned_meta_dct = settings.DEV_SHIB_DCT
            else:
                # cleaned_meta_dct = copy.copy( request_meta_dct )
                cleaned_meta_dct = request_meta_dct.copy()
                for key in request_meta_dct:
                    if 'passenger' in key or 'wsgi.' in key:
                        cleaned_meta_dct.pop( key )
        except Exception as exc:
            err = 'problem with shibboleth info'
            log.exception('Could not read sign-in headers. Exception type, ``%s``.', type(exc).__name__, exc_info=False)
        return ( cleaned_meta_dct, err )

    def validate_shib_dct(self, shib_dct: dict, *, request_id: str) -> tuple[dict, str]:
        """ Checks that minimal info for ILLiad is present.
            Called by prep_shib_dct() """
        log = get_request_logger(__name__, request_id=request_id)
        err = ''
        try:
            assert type(shib_dct) == dict
            if 'Shibboleth-eppn' not in shib_dct:
                err = 'missing `eppn` (`authID`)'
            elif 'Shibboleth-mail' not in shib_dct:
                err = 'missing `email`'
        except Exception as exc:
            err = 'problem validating shib info'
            log.exception('Could not validate sign-in headers. Exception type, ``%s``.', type(exc).__name__, exc_info=False)
        if err:
            log.debug('Identity validation failed. Reason, ``%s``.', err)
        return ( shib_dct, err )

    def make_user_dct( self, shib_dct ):
        assert type(shib_dct) == dict
        user_dct = {
            'eppn': shib_dct['Shibboleth-eppn'],
            'email': shib_dct['Shibboleth-mail'],
            'first_name': shib_dct.get( 'Shibboleth-givenName', '' ),
            'last_name': shib_dct.get( 'Shibboleth-sn', '' ),
            'brown_type': shib_dct.get( 'Shibboleth-brownType', '' ),
            'phone': shib_dct.get( 'Shibboleth-phone', '' ),
            'department': shib_dct.get( 'Shibboleth-department', '' )
            }
        return user_dct

    ## end class Shibber()
