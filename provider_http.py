"""Direct, DNS-pinned HTTPS for authenticated providers; no redirect or proxy.

The socket connects only to an address validated in this connection's single
DNS snapshot. TLS still verifies the original hostname. Injectable requesters in
the calling services remain test seams; browser callers cannot select them.
"""
import http.client
import io
import ipaddress
import socket
import ssl
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, build_opener

_DNS_SLOTS=threading.BoundedSemaphore(8)
_PUBLIC_IO_SLOTS=threading.BoundedSemaphore(16)
PUBLIC_BODY_LIMIT=4_000_000


class NoProviderRedirect(HTTPRedirectHandler):
    def redirect_request(self,request,fp,code,msg,headers,new_url):
        raise HTTPError(request.full_url,code,'provider redirect refused',headers,fp)


def _public_addresses(host,port,timeout):
    """Bound DNS waiting/concurrency and validate every returned address."""
    try:
        literal=ipaddress.ip_address(host)
    except ValueError:
        literal=None
    if literal is not None:
        if not literal.is_global or '%' in host:raise URLError('provider_address_not_public')
        return [literal]
    if not _DNS_SLOTS.acquire(blocking=False):raise URLError('provider_dns_busy')
    done=threading.Event();answers=[];errors=[]
    def lookup():
        try:answers.extend(socket.getaddrinfo(host,port,type=socket.SOCK_STREAM))
        except OSError:errors.append(True)
        finally:_DNS_SLOTS.release();done.set()
    threading.Thread(target=lookup,daemon=True,name='provider-public-dns').start()
    if not done.wait(min(3.0,timeout)):raise URLError('provider_dns_timeout')
    if errors or not answers or len(answers)>64:raise URLError('provider_dns_unavailable')
    addresses=[]
    try:
        for answer in answers:
            value=answer[4][0]
            address=ipaddress.ip_address(value)
            if not address.is_global or '%' in value:raise ValueError()
            if address not in addresses:addresses.append(address)
    except (ValueError,IndexError,TypeError):raise URLError('provider_address_not_public') from None
    # Prefer IPv4 on machines whose resolver returns IPv6 without IPv6 routing.
    return sorted(addresses,key=lambda value:value.version)[:8]


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        if self._tunnel_host:raise URLError('provider_proxy_tunnel_not_supported')
        if not self._context.check_hostname or self._context.verify_mode!=ssl.CERT_REQUIRED:
            raise URLError('provider_tls_verification_required')
        timeout=float(self.timeout) if type(self.timeout) in (int,float) else 30.0
        if not 0<timeout<=30:timeout=30.0
        deadline=time.monotonic()+timeout
        addresses=_public_addresses(self.host,self.port,min(timeout,3.0))
        failure=None
        for address in addresses:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise URLError('provider_connection_timeout')
            sock=socket.socket(socket.AF_INET if address.version==4 else socket.AF_INET6,socket.SOCK_STREAM)
            try:
                sock.settimeout(remaining)
                if self.source_address:sock.bind(self.source_address)
                # Numeric sockaddr, not a hostname: never resolve DNS again.
                sock.connect((str(address),self.port))
                remaining=deadline-time.monotonic()
                if remaining<=0:raise TimeoutError()
                sock.settimeout(remaining)
                self.sock=self._context.wrap_socket(sock,server_hostname=self.host)
                return
            except ssl.SSLError:
                sock.close();raise
            except OSError as exc:
                sock.close();failure=exc
        raise URLError('provider_connection_failed') from failure


class PinnedHTTPSHandler(HTTPSHandler):
    def https_open(self,request):
        return self.do_open(PinnedHTTPSConnection,request,context=self._context)


def _provider_url(value):
    try:
        parsed=urlsplit(value)
        if (parsed.scheme!='https' or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.query or parsed.fragment
                or parsed.hostname.lower()=='localhost' or parsed.hostname.lower().endswith('.local')
                or '\\' in value or any(char.isspace() for char in value)
                or not 0<(parsed.port or 443)<=65535):
            raise ValueError()
    except (AttributeError,ValueError,TypeError):raise URLError('invalid_provider_url') from None
    return parsed


def validate_provider_url(value):
    """Keep the existing BYOK validator's public result without unbounded DNS."""
    try:parsed=_provider_url(str(value or '').strip())
    except URLError:return False,'invalid_provider_url'
    try:_public_addresses(parsed.hostname,parsed.port or 443,3.0)
    except URLError as exc:
        return False,('invalid_provider_url' if exc.reason=='provider_address_not_public'
                      else 'provider_connection_failed')
    return True,''


def provider_urlopen(request,*,timeout):
    try:_provider_url(request.full_url)
    except AttributeError:raise URLError('invalid_provider_url') from None
    # An environment HTTP(S) proxy must not substitute another DNS/connection
    # path after the address checks. OS-level VPN routing remains supported.
    return build_opener(ProxyHandler({}),NoProviderRedirect(),PinnedHTTPSHandler()).open(request,timeout=timeout)


class _BufferedPublicResponse(io.BytesIO):
    """A complete, bounded response; partial or late feeds are never returned."""
    def __init__(self,body,response):
        super().__init__(body)
        self.headers=response.headers
        self.status=getattr(response,'status',200)
        self.code=self.status
        self.url=response.geturl()

    def getcode(self):return self.code
    def geturl(self):return self.url
    def info(self):return self.headers


def public_urlopen(request,*,timeout):
    """Read a public HTTPS feed within one wall deadline, including native DNS.

    Official feed URLs need query parameters. Authenticated AI endpoint rules
    remain separate. A bounded daemon pool contains an OS resolver or a slowly
    dripping response that ignores socket timeouts; timed-out work retains its
    slot until it actually exits, so repeated requests cannot spawn unbounded
    threads. No incomplete response or late worker result escapes this call.
    """
    try:
        value=request.full_url
        parsed=urlsplit(value)
        if '\\' in value or any(char.isspace() for char in value):raise ValueError()
        _provider_url(urlunsplit((parsed.scheme,parsed.netloc,parsed.path,'',parsed.fragment)))
        if isinstance(timeout,bool):raise ValueError()
        seconds=float(timeout)
        if not 0<seconds<=30:raise ValueError()
    except (AttributeError,ValueError,TypeError):raise URLError('invalid_public_feed_request') from None
    slots=_PUBLIC_IO_SLOTS
    if not slots.acquire(blocking=False):raise URLError('public_feed_busy')
    done=threading.Event();result=[];failure=[];expired=threading.Event()
    def receive():
        try:
            opener=build_opener(ProxyHandler({}),NoProviderRedirect(),PinnedHTTPSHandler())
            with opener.open(request,timeout=seconds) as response:
                body=response.read(PUBLIC_BODY_LIMIT+1)
                if len(body)>PUBLIC_BODY_LIMIT:raise URLError('public_feed_response_too_large')
                if not expired.is_set():result.append(_BufferedPublicResponse(body,response))
        except Exception as exc:failure.append(exc)
        finally:slots.release();done.set()
    try:threading.Thread(target=receive,daemon=True,name='public-feed-io').start()
    except RuntimeError:
        slots.release();raise URLError('public_feed_unavailable') from None
    if not done.wait(seconds):
        expired.set();raise URLError('public_feed_timeout')
    if failure:raise failure[0]
    if not result:raise URLError('public_feed_unavailable')
    return result[0]
