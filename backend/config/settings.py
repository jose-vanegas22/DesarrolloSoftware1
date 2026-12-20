import os
from pathlib import Path
from datetime import timedelta
from botocore.config import Config
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv("SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.getenv("DEBUG") == "True"

# HU-71: en produccion se agrega el dominio de Render con la variable ALLOWED_HOSTS (separados por coma)
ALLOWED_HOSTS = ["localhost", "127.0.0.1", *filter(None, os.getenv("ALLOWED_HOSTS", "").split(","))]


# Application definition

INSTALLED_APPS = [
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'drf_spectacular',
    'apps.usuarios',
    'apps.eventos',
    'apps.articulos',
    'apps.salas',
    'apps.agenda',
]

AUTH_USER_MODEL = 'usuarios.Usuario'

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME"),
        "USER": os.getenv("DB_USER"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST"),
        "PORT": os.getenv("DB_PORT"),
        "OPTIONS": {"sslmode": "require"},
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'es-co'

TIME_ZONE = 'America/Bogota'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'



# Archivos subidos (PDF de los articulos) en Supabase Storage por medio del protocolo S3
STORAGES = {
    'default': {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'bucket_name': os.getenv('SUPABASE_S3_BUCKET'),
            'endpoint_url': os.getenv('SUPABASE_S3_ENDPOINT'),
            'region_name': os.getenv('SUPABASE_S3_REGION'),
            'access_key': os.getenv('SUPABASE_S3_ACCESS_KEY_ID'),
            'secret_key': os.getenv('SUPABASE_S3_SECRET_ACCESS_KEY'),
            'file_overwrite': False,
            'querystring_expire': 300,  # Los enlaces firmados de los PDF vencen a los 5 minutos
            # La firma y el estilo de direccion van dentro de Config: con client_config, django-storages ignora signature_version y addressing_style
            'client_config': Config(
                signature_version='s3v4',
                s3={'addressing_style': 'path'},
                request_checksum_calculation='when_required',
                response_checksum_validation='when_required',
            ),
        },
    },
    'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
    },
}

TAMANO_MAXIMO_PDF_MB = 10


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

# Si hay cuenta de correo en el .env se envian correos reales por Gmail; si no, se imprimen en la consola
if os.getenv('EMAIL_HOST_USER'):
    MAILERS = {
        'default': {
            'BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
            'OPTIONS': {
                'host': 'smtp.gmail.com',
                'port': 587,
                'username': os.getenv('EMAIL_HOST_USER'),
                'password': os.getenv('EMAIL_HOST_PASSWORD'),
                'use_tls': True,
            },
        },
    }
else:
    MAILERS = {
        'default': {
            'BACKEND': 'django.core.mail.backends.console.EmailBackend',
        },
    }


# Aqui añadimos la configuracion DRF
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}

# Aqui se encuentra la configuracion JWT donde se define el tiempo de vida del token de acceso y del token de refresco
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(minutes=120),
    'UPDATE_LAST_LOGIN': True, # Para que se actualice la fecha de ultimo login del usuario cada vez que se refresque el token
}

# Aqui añadimos la configuracion CORS
# HU-71: en produccion se agrega la URL de Vercel con la variable CORS_ALLOWED_ORIGINS (separadas por coma)
CORS_ALLOWED_ORIGINS = [
    'http://localhost:5173',
    *filter(None, os.getenv('CORS_ALLOWED_ORIGINS', '').split(',')),
]

# Para la documentacion con el Swagger UI
SPECTACULAR_SETTINGS = {
    'TITLE': 'API Conecta',
    'DESCRIPTION': 'API para la gestión de conferencias.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'ENUM_NAME_OVERRIDES': {'LineaTematicaEnum': 'apps.articulos.models.Articulo.LineaTematica'},
}

# Aqui añadimos la configuracion de reCAPTCHA
RECAPTCHA_SECRET_KEY = os.getenv('RECAPTCHA_SECRET_KEY')
LOGIN_MAX_INTENTOS = 5
LOGIN_MINUTOS_BLOQUEO = 15

# Recuperacion de contraseña
CODIGO_RECUPERACION_MINUTOS = 15
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL') or 'Conecta <no-responder@conecta.local>'
CODIGO_RECUPERACION_MAX_INTENTOS = 5

FRONTEND_URL = os.getenv('FRONTEND_URL') or 'http://localhost:5173'  # Para los enlaces de los correos
