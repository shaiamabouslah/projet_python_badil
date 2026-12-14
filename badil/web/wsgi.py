import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "badil.web.settings")
application = get_wsgi_application()

from badil.web import warmup  # noqa: E402

warmup.start()
