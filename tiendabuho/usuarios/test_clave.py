"""Recuperar y cambiar la contraseña."""
import re
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

Usuario = get_user_model()
CLAVE = "Una-clave-larga-2026"
NUEVA = "Otra-clave-segura-2027"


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   FRONTEND_URL='http://localhost:5173')
class ClaveTests(TestCase):
    def setUp(self):
        cache.clear()
        self.api = APIClient()
        self.usuario = Usuario.objects.create_user('ana', 'ana@correo.com', CLAVE)

    def recuperar(self, correo='ana@correo.com'):
        return self.api.post('/api/v1/auth/recuperar/', {'correo': correo}, format='json')

    def enlace(self):
        url = re.search(r'http://localhost:5173/recuperar-clave\?\S+', mail.outbox[-1].body).group(0)
        q = parse_qs(urlparse(url).query)
        return q['uid'][0], q['token'][0]

    def test_siempre_200_y_mismo_mensaje(self):
        existe, no_existe = self.recuperar('ANA@correo.com'), self.recuperar('nadie@correo.com')
        self.assertEqual((existe.status_code, no_existe.status_code), (200, 200))
        self.assertEqual(existe.data, no_existe.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['ana@correo.com'])

    def test_confirmar_con_el_enlace(self):
        self.recuperar()
        uid, token = self.enlace()
        resp = self.api.post('/api/v1/auth/recuperar/confirmar/', {'uid': uid, 'token': token, 'nueva': NUEVA},
                             format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(NUEVA))
        # El enlace sirve una sola vez
        resp = self.api.post('/api/v1/auth/recuperar/confirmar/', {'uid': uid, 'token': token, 'nueva': 'Otra-mas-2028'},
                             format='json')
        self.assertEqual(resp.status_code, 400)

    def test_token_invalido_y_clave_debil(self):
        self.recuperar()
        uid, token = self.enlace()
        malo = self.api.post('/api/v1/auth/recuperar/confirmar/', {'uid': uid, 'token': 'x-y', 'nueva': NUEVA},
                             format='json')
        self.assertEqual(malo.status_code, 400)
        debil = self.api.post('/api/v1/auth/recuperar/confirmar/', {'uid': uid, 'token': token, 'nueva': '123'},
                              format='json')
        self.assertEqual(debil.status_code, 400)
        self.assertIn('nueva', debil.data['campos'])

    def test_cambiar_clave_con_sesion(self):
        self.api.force_authenticate(self.usuario)
        mala = self.api.post('/api/v1/auth/cambiar-clave/', {'actual': 'no-es', 'nueva': NUEVA}, format='json')
        self.assertEqual(mala.status_code, 400)
        self.assertIn('actual', mala.data['campos'])
        buena = self.api.post('/api/v1/auth/cambiar-clave/', {'actual': CLAVE, 'nueva': NUEVA}, format='json')
        self.assertEqual(buena.status_code, 200)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(NUEVA))

    def test_cambiar_clave_exige_sesion(self):
        self.assertEqual(self.api.post('/api/v1/auth/cambiar-clave/', {'actual': CLAVE, 'nueva': NUEVA},
                                       format='json').status_code, 401)

    def test_limite_de_peticiones(self):
        for _ in range(10):
            self.recuperar('nadie@correo.com')
        self.assertEqual(self.recuperar('nadie@correo.com').status_code, 429)
