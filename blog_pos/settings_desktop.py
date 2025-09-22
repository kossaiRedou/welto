# -*- coding: utf-8 -*-
"""
Configuration Django optimisée pour l'application desktop DAMA
"""

from .settings import *
import os

# ================================
# MODE DESKTOP
# ================================
DEBUG = False  # Mode production pour plus de performance
DESKTOP_MODE = True

# Hosts autorisés pour desktop
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']

# ================================
# BASE DE DONNÉES OPTIMISÉE
# ================================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': os.path.join(BASE_DIR, 'dama_desktop.db'),
        'OPTIONS': {
            'timeout': 20,
            'check_same_thread': False,  # Important pour les threads multiples
        }
    }
}

# ================================
# OPTIMISATIONS PERFORMANCE
# ================================

# Cache en mémoire pour accélérer les requêtes
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'dama-desktop-cache',
        'OPTIONS': {
            'MAX_ENTRIES': 1000,
            'CULL_FREQUENCY': 3,
        }
    }
}

# Sessions en cache pour plus de rapidité
SESSION_ENGINE = 'django.contrib.sessions.backends.cache'
SESSION_CACHE_ALIAS = 'default'
SESSION_COOKIE_AGE = 86400  # 24 heures

# ================================
# FICHIERS STATIQUES OPTIMISÉS
# ================================
STATIC_ROOT = os.path.join(BASE_DIR, 'static_desktop')
STATIC_URL = '/static/'

# Optimisation des fichiers statiques
STATICFILES_STORAGE = 'django.contrib.staticfiles.storage.StaticFilesStorage'

# ================================
# SÉCURITÉ DESKTOP
# ================================
SECRET_KEY = 'dama-desktop-key-change-in-production'

# Désactiver les protections web non nécessaires
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_BROWSER_XSS_FILTER = False
SECURE_CONTENT_TYPE_NOSNIFF = False

# ================================
# LOGGING OPTIMISÉ
# ================================
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'level': 'WARNING',  # Seulement les erreurs importantes
            'class': 'logging.FileHandler',
            'filename': os.path.join(BASE_DIR, 'logs', 'dama_desktop.log'),
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['file'],
            'level': 'WARNING',
            'propagate': False,
        },
        'dama': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}

# ================================
# DÉSACTIVER FONCTIONNALITÉS WEB NON NÉCESSAIRES
# ================================

# Pas d'email en desktop
EMAIL_BACKEND = 'django.core.mail.backends.dummy.EmailBackend'

# Désactiver les checks système non critiques
SILENCED_SYSTEM_CHECKS = [
    'security.W001',  # SECURE_SSL_REDIRECT
    'security.W004',  # SECURE_HSTS_SECONDS
    'security.W008',  # SECURE_SSL_REDIRECT
    'security.W012',  # SESSION_COOKIE_SECURE
    'security.W016',  # CSRF_COOKIE_SECURE
    'security.W019',  # X-Frame-Options
    'security.W020',  # ALLOWED_HOSTS
    'security.W021',  # SECURE_BROWSER_XSS_FILTER
    'security.W022',  # SECURE_CONTENT_TYPE_NOSNIFF
]

# ================================
# MIDDLEWARE OPTIMISÉ
# ================================
MIDDLEWARE = [
    'django.middleware.cache.UpdateCacheMiddleware',  # Cache en premier
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'users.middleware.SetupMiddleware',
    'django.middleware.cache.FetchFromCacheMiddleware',  # Cache en dernier
]

# ================================
# TEMPLATES OPTIMISÉS
# ================================
TEMPLATES[0]['OPTIONS']['context_processors'] = [
    'django.template.context_processors.request',
    'django.contrib.auth.context_processors.auth',
    'django.contrib.messages.context_processors.messages',
    # Retirer debug pour plus de performance
]

# Cache des templates
TEMPLATES[0]['OPTIONS']['loaders'] = [
    ('django.template.loaders.cached.Loader', [
        'django.template.loaders.filesystem.Loader',
        'django.template.loaders.app_directories.Loader',
    ]),
]

# ================================
# CONFIGURATION CACHE
# ================================
CACHE_MIDDLEWARE_ALIAS = 'default'
CACHE_MIDDLEWARE_SECONDS = 300  # 5 minutes
CACHE_MIDDLEWARE_KEY_PREFIX = 'dama_desktop'

# ================================
# OPTIMISATIONS DIVERSES
# ================================

# Désactiver les migrations automatiques en production
if not DEBUG:
    MIGRATION_MODULES = {
        'admin': None,
        'auth': None,
        'contenttypes': None,
        'sessions': None,
    }

# Optimiser les requêtes
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Timezone
USE_TZ = False  # Simplifier pour desktop local

print("[DAMA] Configuration desktop chargée - Mode optimisé activé")
