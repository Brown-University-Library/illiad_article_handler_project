import json
import logging
import os
import subprocess
import sys
from itertools import groupby
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from django.core.cache import cache
from django.http import HttpResponseNotFound, HttpResponseRedirect
from django.test import Client, SimpleTestCase, override_settings
from requests.exceptions import ConnectionError as RequestsConnectionError

from illiad_article_handler_app.lib.illiad_helper import IlliadUserManager


class ProblemRedirectTestCase(SimpleTestCase):
    def assert_problem_redirect(self, response: object, problem: str) -> None:
        """
        Checks that the redirect only carries the problem and its signed request ID to the local page.
        """
        assert isinstance(response, HttpResponseRedirect)
        self.assertEqual(response.status_code, 302)
        location = urlsplit(response.headers['Location'])
        self.assertEqual(location._replace(query='').geturl(), '/message/')
        query = parse_qs(location.query)
        self.assertEqual(set(query), {'problem', 'signed_request_id'})
        self.assertEqual(query['problem'], [problem])
        self.assertEqual(len(query['signed_request_id']), 1)


@override_settings(
    DEV_SHIB_DCT={'Shibboleth-eppn': 'reader@example.invalid', 'Shibboleth-mail': 'reader@example.invalid'},
    ILLIAD_PUBLIC_URL_ROOT='https://illiad.example.invalid/',
)
class ArticleRequestTests(ProblemRedirectTestCase):
    def test_registered_reader(self) -> None:
        """
        Checks that the redirect preserves repeated fields and encodes punctuation.
        """
        status = {'blocked': False, 'disavowed': False, 'interpreted_new_user': False}
        with patch('illiad_article_handler_app.lib.illiad_helper.requests.get') as lookup:
            lookup.return_value.content = json.dumps({'response': {'status_data': status}}).encode()
            response = self.client.get('/openurl/', {'title': ['first: article', 'second & last']})
        self.assertEqual(lookup.call_args.kwargs['params'], {'user': 'reader'})
        self.assertRedirects(
            response,
            'https://illiad.example.invalid/?title=first%3A+article&title=second+%26+last',
            fetch_redirect_response=False,
        )

    def test_debug_log_when_account_check_fails(self) -> None:
        """
        Checks that the view logs why it continues without including reader or article details.
        """
        with (
            patch(
                'illiad_article_handler_app.views.IlliadUserManager.manage_illiad_user_check',
                return_value='problem with ILLiad new-user check',
            ),
            self.assertLogs('illiad_article_handler_app.views', level='DEBUG') as captured,
        ):
            response = self.client.get('/openurl/', {'title': 'sample-article-title'})

        self.assertRedirects(
            response, 'https://illiad.example.invalid/?title=sample-article-title', fetch_redirect_response=False
        )
        messages = '\n'.join(captured.output)
        self.assertIn('Continuing to the article form', messages)
        self.assertNotIn('reader@example.invalid', messages)
        self.assertNotIn('sample-article-title', messages)

    @override_settings(DEV_SHIB_DCT={})
    def test_missing_identity(self) -> None:
        """
        Checks that missing identity information sends the reader to the problem page.
        """
        with patch('illiad_article_handler_app.lib.illiad_helper.requests.get') as lookup:
            response = self.client.get('/openurl/')
        lookup.assert_not_called()
        self.assert_problem_redirect(response, 'missing `eppn` (`authID`)')

    def test_blocked_reader(self) -> None:
        """
        Checks that ILLiad can send a blocked reader to the problem page.
        """
        status = {'blocked': True, 'disavowed': False, 'interpreted_new_user': False}
        with patch('illiad_article_handler_app.lib.illiad_helper.requests.get') as lookup:
            lookup.return_value.content = json.dumps({'response': {'status_data': status}}).encode()
            response = self.client.get('/openurl/')
        self.assert_problem_redirect(response, 'problem with ILLiad status')

    def test_message_header(self) -> None:
        """
        Checks that two problem pages reuse the same header and show the reader's message.
        """
        cache.clear()
        self.addCleanup(cache.clear)
        with (
            patch(
                'illiad_article_handler_app.lib.message_helper.requests.get',
                return_value=Mock(content=b'<header>Test</header>'),
            ) as fetch,
            patch('illiad_article_handler_app.lib.request_logging.secrets.token_hex', side_effect=['12345678', '76543210']),
            self.assertLogs('illiad_article_handler_app.lib.message_helper', level='DEBUG') as captured,
        ):
            for query in ({'problem': 'Unavailable'}, {'problem': 'Unavailable', 'signed_request_id': 'abcdef0:invalid'}):
                response = self.client.get('/message/', query)
                self.assertContains(response, '<header>Test</header>')
                self.assertContains(response, 'unavailable')
        fetch.assert_called_once()
        logfile = logging.getHandlerByName('logfile')
        assert logfile is not None
        for record, expected_id in zip(captured.records, ('1234567', '7654321'), strict=True):
            self.assertIn(f' (request_id={expected_id}) ', logfile.format(record))

    @override_settings(DEBUG=False)
    def test_error_check_with_debug_off(self) -> None:
        """
        Checks that the debug-only view returns a 404 when debugging is disabled.
        """
        self.assertIsInstance(self.client.get('/error_check/'), HttpResponseNotFound)


@override_settings(ALLOWED_HOSTS=['catalog.example.invalid'], ILLIAD_PUBLIC_URL_ROOT='https://illiad.example.invalid/')
class RequestLoggingTests(ProblemRedirectTestCase):
    def assert_request_id_logged(self, records: list[logging.LogRecord]) -> str:
        """
        Checks that every entry has one shared request ID and the application log prints it.
        """
        self.assertTrue(records)
        logfile = logging.getHandlerByName('logfile')
        assert logfile is not None
        request_id = getattr(records[0], 'request_id', '')
        self.assertRegex(request_id, r'^[0-9a-f]{7}$')
        for record in records:
            self.assertEqual(getattr(record, 'request_id', None), request_id)
            self.assertIn(f' (request_id={request_id}) ', logfile.format(record))
        return request_id

    def test_interleaved_requests_keep_separate_ids(self) -> None:
        """
        Checks that a second request can finish during an ILLiad lookup without changing the first request's ID.
        """
        with (
            patch.dict(
                self.client.defaults,
                {
                    'HTTP_HOST': 'catalog.example.invalid',
                    'Shibboleth-eppn': 'private-test-account',
                    'Shibboleth-mail': 'private-test-email',
                },
            ),
            patch('illiad_article_handler_app.lib.request_logging.secrets.token_hex', side_effect=['01234567', '89abcdef']),
            patch('illiad_article_handler_app.lib.illiad_helper.requests.get', side_effect=self.lookup_with_second_request),
            self.assertLogs('illiad_article_handler_app', level='DEBUG') as captured,
        ):
            response = self.client.get('/openurl/', {'title': 'private-test-article'})
        self.assertRedirects(
            response, 'https://illiad.example.invalid/?title=private-test-article', fetch_redirect_response=False
        )
        runs = [list(run) for _, run in groupby(captured.records, key=lambda record: getattr(record, 'request_id', None))]
        self.assertEqual(len(runs), 3)
        first_id = self.assert_request_id_logged(runs[0] + runs[2])
        second_id = self.assert_request_id_logged(runs[1])
        self.assertNotEqual(first_id, second_id)
        self.assertIn('Redirecting to the problem page', runs[1][-1].getMessage())
        self.assertIn('Redirecting to the ILLiad article form', runs[2][-1].getMessage())

    def test_problem_page_keeps_the_handler_id_on_cache_miss_and_hit(self) -> None:
        """
        Checks the full blocked-reader flow twice, including the cache miss and subsequent hit on the problem page.
        """
        cache.clear()
        self.addCleanup(cache.clear)
        status = {'blocked': True, 'disavowed': False, 'interpreted_new_user': False}
        lookup = Mock(status_code=200, content=json.dumps({'response': {'status_data': status}}).encode())
        with (
            patch.dict(
                self.client.defaults,
                {
                    'HTTP_HOST': 'catalog.example.invalid',
                    'Shibboleth-eppn': 'private-test-account',
                    'Shibboleth-mail': 'private-test-email',
                },
            ),
            patch('requests.get', side_effect=[lookup, Mock(content=b'<header>Test</header>'), lookup]),
        ):
            for expected in ('pattern-header not in cache', 'pattern-header in cache'):
                with (
                    self.subTest(expected=expected),
                    self.assertLogs('illiad_article_handler_app', level='DEBUG') as captured,
                ):
                    response = self.client.get('/openurl/', follow=True)
                    self.assertContains(response, '<header>Test</header>')
                    self.assert_request_id_logged(captured.records)
                    self.assertIn('blocked or disavowed', '\n'.join(captured.output))
                    self.assertEqual(captured.records[-1].getMessage(), expected)

    def lookup_with_second_request(self, *_args: object, **_kwargs: object) -> Mock:
        """
        Starts a request without identity headers before returning the first request's simulated ILLiad response.
        Called by: test_interleaved_requests_keep_separate_ids()
        """
        Client().get('/openurl/', HTTP_HOST='catalog.example.invalid')
        status = {'blocked': False, 'disavowed': False, 'interpreted_new_user': False}
        return Mock(status_code=200, content=json.dumps({'response': {'status_data': status}}).encode())

    def test_reader_and_article_details_stay_out_of_logs(self) -> None:
        """
        Checks application logs for both redirects using simulated sign-in headers and an ILLiad response.
        """
        headers = {
            'HTTP_HOST': 'catalog.example.invalid',
            'HTTP_COOKIE': 'session=private-test-cookie',
            'HTTP_AUTHORIZATION': 'Bearer private-test-token',
            'REMOTE_ADDR': '192.0.2.45',
            'Shib-Session-ID': 'private-test-session',
            'Shibboleth-eppn': 'private-test-account@example.invalid',
            'Shibboleth-mail': 'private-test-contact@example.invalid',
            'Shibboleth-givenName': 'private-test-name',
            'Shibboleth-phone': 'private-test-phone',
            'Shibboleth-department': 'private-test-department',
        }
        for blocked in (False, True):
            status = {'blocked': blocked, 'disavowed': False, 'interpreted_new_user': False}
            body = {'response': {'status_data': status, 'note': 'private-test-response'}}
            with (
                self.subTest(blocked=blocked),
                patch.dict(self.client.defaults, headers),
                patch(
                    'illiad_article_handler_app.lib.illiad_helper.requests.get',
                    return_value=Mock(
                        status_code=200,
                        content=json.dumps(body).encode(),
                    ),
                ),
                self.assertLogs('illiad_article_handler_app', level='DEBUG') as captured,
            ):
                response = self.client.get('/openurl/', {'title': 'private-test-article'})
                if blocked:
                    self.assert_problem_redirect(response, 'problem with ILLiad status')
                else:
                    self.assertRedirects(
                        response, 'https://illiad.example.invalid/?title=private-test-article', fetch_redirect_response=False
                    )
                logs = '\n'.join(captured.output)
                self.assert_request_id_logged(captured.records)
                self.assertNotIn('private-test-', logs)
                self.assertNotIn(headers['REMOTE_ADDR'], logs)
                self.assertIn('200', logs)
                self.assertIn(
                    'Redirecting to the problem page' if blocked else 'Redirecting to the ILLiad article form', logs
                )

    def test_lookup_error_logs_only_the_exception_type(self) -> None:
        """
        Checks that a failed lookup logs the exception type and preserves the fallback redirect.
        """
        with (
            patch.dict(
                self.client.defaults,
                {
                    'HTTP_HOST': 'catalog.example.invalid',
                    'Shibboleth-eppn': 'private-test-account',
                    'Shibboleth-mail': 'private-test-email',
                },
            ),
            patch(
                'illiad_article_handler_app.lib.illiad_helper.requests.get',
                side_effect=RequestsConnectionError('private-test-url?user=private-test-account'),
            ),
            self.assertLogs('illiad_article_handler_app', level='DEBUG') as captured,
        ):
            response = self.client.get('/openurl/', {'title': 'private-test-article'})
        self.assertRedirects(
            response, 'https://illiad.example.invalid/?title=private-test-article', fetch_redirect_response=False
        )
        logs = '\n'.join(captured.output)
        self.assertIn('ConnectionError', logs)
        self.assert_request_id_logged(captured.records)
        self.assertIn('Continuing to the article form', logs)
        self.assertNotIn('private-test-', logs)

    def test_redirect_error_uses_the_handler_request_id(self) -> None:
        """
        Checks that the redirect helper and the view log a failed redirect with the same ID.
        """
        with (
            patch.dict(
                self.client.defaults,
                {
                    'HTTP_HOST': 'catalog.example.invalid',
                    'Shibboleth-eppn': 'private-test-account',
                    'Shibboleth-mail': 'private-test-email',
                },
            ),
            patch.object(IlliadUserManager, 'manage_illiad_user_check', return_value=''),
            patch('django.http.QueryDict.urlencode', side_effect=ValueError('private-test-value')),
            self.assertLogs('illiad_article_handler_app', level='DEBUG') as captured,
        ):
            response = self.client.get('/openurl/')
        self.assert_problem_redirect(response, 'problem preparing ILLiad redirect')
        self.assert_request_id_logged(captured.records)
        self.assertIn('Could not prepare the article redirect', '\n'.join(captured.output))
        self.assertNotIn('private-test-', '\n'.join(captured.output))

    @override_settings(ILLIAD_API_KEY='private-test-key')
    def test_registration_and_account_update_logs(self) -> None:
        """
        Checks that account changes log HTTP status without recording credentials, reader fields or response bodies.
        """
        reader = {
            key: f'private-test-{key}'
            for key in ('eppn', 'name_first', 'name_last', 'email', 'brown_type', 'phone', 'department')
        }
        body = b'{"response":{"status_data":{"status":"registered"},"note":"private-test-response"}}'
        manager = IlliadUserManager()
        with (
            patch(
                'illiad_article_handler_app.lib.illiad_helper.requests.post',
                return_value=Mock(status_code=201, content=body),
            ),
            self.assertLogs('illiad_article_handler_app', level='DEBUG') as captured,
        ):
            request_id = '0123456'
            self.assertTrue(manager.create_new_user(reader, request_id=request_id))
            manager.check_illiad_type(reader, request_id=request_id)
        logs = '\n'.join(captured.output)
        self.assertEqual(self.assert_request_id_logged(captured.records), request_id)
        self.assertIn('201', logs)
        self.assertNotIn('private-test-', logs)

    def test_unsuccessful_registration_still_opens_the_article_form(self) -> None:
        """
        Checks that a registration failure is visible in the log and the reader can continue.
        """
        status = {'blocked': False, 'disavowed': False, 'interpreted_new_user': True}
        body = json.dumps({'response': {'status_data': status}}).encode()
        with (
            patch(
                'illiad_article_handler_app.lib.illiad_helper.requests.get', return_value=Mock(status_code=200, content=body)
            ),
            patch.object(IlliadUserManager, 'create_new_user', return_value=False),
            override_settings(
                ALLOWED_HOSTS=['testserver'],
                DEV_SHIB_DCT={
                    'Shibboleth-eppn': 'private-test-account',
                    'Shibboleth-mail': 'private-test-email',
                },
            ),
            self.assertLogs('illiad_article_handler_app', level='DEBUG') as captured,
        ):
            response = self.client.get('/openurl/', {'title': 'private-test-article'})
        self.assertRedirects(
            response, 'https://illiad.example.invalid/?title=private-test-article', fetch_redirect_response=False
        )
        logs = '\n'.join(captured.output)
        self.assertIn('ILLiad registration did not complete', logs)
        self.assert_request_id_logged(captured.records)
        self.assertIn('Continuing to the article form', logs)
        self.assertNotIn('private-test-', logs)


class SettingsFileTests(SimpleTestCase):
    def test_outer_dotenv(self) -> None:
        """
        Checks that the outer file wins from another working directory and preserves literal dollar signs.
        """
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as directory:
            outer = Path(directory)
            config = outer / 'checkout' / 'config'
            config.mkdir(parents=True)
            settings_file = config / 'settings.py'
            copyfile(root / 'config' / 'settings.py', settings_file)
            (outer / '.env').write_text('ILL_ART_HNDLR__SECRET_KEY="literal-${USER}"\n', encoding='utf-8')
            env = os.environ.copy()
            env.pop('PYTHON_DOTENV_DISABLED', None)
            env['ILL_ART_HNDLR__SECRET_KEY'] = 'inherited'
            result = subprocess.run(
                [
                    sys.executable,
                    '-c',
                    "import runpy, sys; print(runpy.run_path(sys.argv[1])['SECRET_KEY'])",
                    str(settings_file),
                ],
                cwd=config,
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertEqual(result.stdout.strip(), 'literal-${USER}')
