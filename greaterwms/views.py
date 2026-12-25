from django.http import StreamingHttpResponse, JsonResponse, Http404
from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.views.static import serve as static_serve
from wsgiref.util import FileWrapper
import mimetypes

SPA_ROOT = str(settings.BASE_DIR / 'templates' / 'dist' / 'spa')


def spa_static(request, path):
    try:
        resp = static_serve(request, path, document_root=SPA_ROOT)
    except SuspiciousFileOperation:
        raise Http404
    resp['Cache-Control'] = "max-age=864000000000"
    return resp


def favicon(request):
    path = str(settings.BASE_DIR) + '/static/img/logo.png'
    content_type, encoding = mimetypes.guess_type(path)
    resp = StreamingHttpResponse(FileWrapper(open(path, 'rb')), content_type=content_type)
    resp['Cache-Control'] = "max-age=864000000000"
    return resp


def myip(request):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(('8.8.8.8', 80))
    print(s.getsockname()[0])
    ip = s.getsockname()[0]
    s.close()
    return JsonResponse({"ip": ip})
