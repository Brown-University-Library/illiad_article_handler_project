import json
import os
import subprocess
import sys
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.http import HttpResponseNotFound
from django.test import SimpleTestCase, override_settings


@override_settings(
    DEV_SHIB_DCT={'Shibboleth-eppn': 'reader@example.invalid', 'Shibboleth-mail': 'reader@example.invalid'},
    ILLIAD_PUBLIC_URL_ROOT='https://illiad.example.invalid/',
)
class ArticleRequestTests(SimpleTestCase):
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
        self.assertRedirects(
            response, '/message/?problem=missing+%60eppn%60+%28%60authID%60%29', fetch_redirect_response=False
        )

    def test_blocked_reader(self) -> None:
        """
        Checks that ILLiad can send a blocked reader to the problem page.
        """
        status = {'blocked': True, 'disavowed': False, 'interpreted_new_user': False}
        with patch('illiad_article_handler_app.lib.illiad_helper.requests.get') as lookup:
            lookup.return_value.content = json.dumps({'response': {'status_data': status}}).encode()
            response = self.client.get('/openurl/')
        self.assertRedirects(response, '/message/?problem=problem+with+ILLiad+status', fetch_redirect_response=False)

    def test_message_header(self) -> None:
        """
        Checks that two problem pages reuse the same header and show the reader's message.
        """
        cache.clear()
        self.addCleanup(cache.clear)
        with patch(
            'illiad_article_handler_app.lib.message_helper.requests.get', return_value=Mock(content=b'<header>Test</header>')
        ) as fetch:
            for _ in range(2):
                response = self.client.get('/message/', {'problem': 'Unavailable'})
                self.assertContains(response, '<header>Test</header>')
                self.assertContains(response, 'unavailable')
        fetch.assert_called_once()

    @override_settings(DEBUG=False)
    def test_error_check_with_debug_off(self) -> None:
        """
        Checks that the debug-only view returns a 404 when debugging is disabled.
        """
        self.assertIsInstance(self.client.get('/error_check/'), HttpResponseNotFound)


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
