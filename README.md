# ILLiad article handler

This Django application takes a library reader from an OpenURL link to an ILLiad article-request form. It uses no local database.

[How it works](#how-it-works) · [Local installation](#local-installation) · [Usage](#usage) · [Tests](#tests) · [Primary dependencies](#primary-dependencies)

## How it works

The handler reads the reader's Shibboleth identity and checks their ILLiad account through an API. For a new reader it attempts registration. It redirects the browser to ILLiad with the original article parameters, including repeated fields. If identity information is missing or ILLiad reports a blocked account, the handler redirects to a problem page.

## Local installation

With Git and uv installed, run these commands from the directory where you want to keep the checkout.

```bash
mkdir -p illiad_article_handler_stuff
cd illiad_article_handler_stuff
git clone https://github.com/birkin/illiad_article_handler_project.git
cd illiad_article_handler_project
uv sync --locked --group local
(umask 077 && cp -n example.env ../.env)
```

uv installs the versions recorded in [uv.lock](uv.lock). The copy command leaves an existing `../.env` alone. Django loads that file at startup, even when you start the app from a different directory. Values in the file take precedence over inherited variables with the same names. You don't need to source it.

## Usage

```bash
uv run ./manage.py check
uv run ./manage.py runserver 127.0.0.1:8000
```

Open [the local information page](http://127.0.0.1:8000/info/) to confirm that the app is running. This page makes no external calls.

For an end-to-end request, configure development service URLs, credentials, and a test reader in `../.env`. Then open `/openurl/` with the article's OpenURL parameters. This route contacts the configured ILLiad service and may create an account. The message page fetches and caches a header from the configured header service. The example file uses placeholder service addresses.

## Tests

```bash
uv run ./run_tests.py
uv run ./run_tests.py illiad_article_handler_app.tests.ArticleRequestTests
```

Both commands use synthetic settings from [example.env](example.env) and skip the private `../.env`. The tests simulate the service responses. They do not contact ILLiad, send email, create accounts, or need a database.

## Primary dependencies

[pyproject.toml](pyproject.toml) declares three direct dependencies. uv records their supporting packages in the lockfile.

- **Django** handles routes, views, templates, caching, and tests.
- **requests** calls the ILLiad and page-header services in [the application helpers](illiad_article_handler_app/lib/).
- **python-dotenv** reads the settings file in [config/settings.py](config/settings.py).

[config/requirements.pip](config/requirements.pip) records the old environment. Use uv for current installations.
