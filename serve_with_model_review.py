"""Native launcher for the same wrapped application used by Docker."""
import os
from wsgiref.simple_server import make_server

import app as core
from low_tf_wsgi import application


def validate_native_host(host):
    """Preserve the additional non-loopback checks from the original launcher."""
    public = host not in {'127.0.0.1', 'localhost', '::1'}
    if public:
        if len(core.get_webhook_secret()) < 24:
            raise RuntimeError('Public hosting requires a saved webhook secret of at least 24 characters.')
        if os.getenv('ARASH_PUBLIC_HTTPS') != '1':
            raise RuntimeError('Public hosting requires HTTPS and ARASH_PUBLIC_HTTPS=1.')
        with core.db() as con:
            admins = con.execute("SELECT password_hash FROM users WHERE role='admin' AND active=1").fetchall()
        if any(core.password_ok('admin', row['password_hash']) for row in admins):
            raise RuntimeError('Change the default admin password before public hosting.')
    return public


def main():
    host = os.getenv('ARASH_HOST', '127.0.0.1')
    port = int(os.getenv('ARASH_PORT', '8000'))
    public = validate_native_host(host)
    print(f'Arash AI Python is running: http://{host}:{port}')
    try:
        from waitress import serve
    except ImportError:
        serve = None
    if serve:
        serve(application, host=host, port=port, threads=8, channel_timeout=30)
    else:
        if public:
            raise RuntimeError('Public hosting requires the waitress package. Install requirements.txt first.')
        print('Local test server is active. Install requirements.txt before public hosting.')
        with make_server(host, port, application) as server:
            server.serve_forever()


if __name__ == '__main__':
    main()
