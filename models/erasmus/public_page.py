# -*- coding: utf-8 -*-
"""Issue #1044 - the title and the date of a public web page, to propose them for a diffusion action.

Why not Odoo's own link preview (mail.tools.link_preview): it follows a redirect to any address,
an internal one included, and reads no date. Here every connection, the one after a redirect too,
goes to an address already checked: the name is resolved once, every address it gives must be
public, and the socket is opened to that same address (so a name that answers something else the
second time gains nothing). Plain helpers with no access check: the caller makes it."""

import html
import http.client
import ipaddress
import json
import logging
import socket
import ssl
import threading
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import lxml.html

_logger = logging.getLogger(__name__)

TIMEOUT = 4  # Seconds for each connection and each read...
TOTAL_TIMEOUT = 8  # ...and for each page, however slowly it answers.
MAX_BYTES = 512 * 1024
MAX_REDIRECTS = 4
PORTS = {'http': 80, 'https': 443}
# What a shared link carries to follow who clicks it, never part of the page's address.
TRACKING = ('utm_', 'fbclid', 'gclid', 'igsh', 'mc_cid', 'mc_eid')
NOT_FOUND = {'title': '', 'date': False}
DATE_PATHS = (
    "//meta[@property='article:published_time']/@content", "//meta[@itemprop='datePublished']/@content",
    "//meta[@name='date' or @name='DC.date.issued' or @name='DC.date.created']/@content",
    "//*[@itemprop='datePublished']/@datetime", "//article//time[@pubdate or contains(@class, 'published')]/@datetime",
    # The centre's website (Plone) only writes the last change when the news has no publication date.
    "//*[contains(@class, 'documentPublished')]//*[contains(@class, 'pat-moment')]/text()",
    "//*[contains(@class, 'documentModified')]//*[contains(@class, 'pat-moment')]/text()",
)


class NotPublicAddress(Exception):
    """The link (or where it redirects to) is not a public web address."""


def _is_public(address):
    ip = ipaddress.ip_address(address.split('%')[0])
    embedded = getattr(ip, 'ipv4_mapped', None) or getattr(ip, 'sixtofour', None)
    if embedded and not embedded.is_global:
        return False
    # NAT64 (64:ff9b::/96) carries an IPv4 address that may be internal.
    if ip.version == 6 and ip in ipaddress.ip_network('64:ff9b::/96'):
        return False
    return ip.is_global and not ip.is_multicast


def check_public_url(url):
    """Refuse what no name lookup is needed to see: another scheme, a user in the address, another
    port, or an internal host. Returns the address split."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname or '', parts.port
    except ValueError as error:
        raise NotPublicAddress(url) from error
    if parts.scheme not in PORTS or not host or parts.username is not None or port not in (None, PORTS[parts.scheme]):
        raise NotPublicAddress(url)
    try:
        public = _is_public(host)
    except ValueError:  # A name, not an IP address.
        name = host.rstrip('.').lower()
        public = '.' in name and not name.endswith(('.local', '.localhost', '.internal', '.lan', '.home.arpa'))
    if not public:
        raise NotPublicAddress(url)
    return parts


def link_key(url):
    """The same page written in two ways gives the same key: no scheme, "www.", final slash,
    fragment or tracking parameters."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    query = urlencode(sorted((name, value) for name, value in parse_qsl(parts.query, keep_blank_values=True)
                             if not name.lower().startswith(TRACKING)))
    return urlunsplit(('', (parts.hostname or '').removeprefix('www.'), parts.path.rstrip('/'), query, ''))


def _public_connection(address, timeout=TIMEOUT, source_address=None):
    """http.client's way to open its socket: only to a public address, the very one checked."""
    host, port = address
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not found or not all(_is_public(sockaddr[0]) for *_rest, sockaddr in found):
        raise NotPublicAddress(host)
    error = None
    for family, kind, proto, _name, sockaddr in found:
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout)
            sock.connect(sockaddr)
            return sock
        except OSError as failed:
            sock.close()
            error = failed
    raise error


def _request(url):
    """(status, headers, first MAX_BYTES of the body) of one address, following nothing."""
    parts = check_public_url(url)
    if parts.scheme == 'https':
        connection = http.client.HTTPSConnection(parts.hostname, timeout=TIMEOUT, context=ssl.create_default_context())
    else:
        connection = http.client.HTTPConnection(parts.hostname, timeout=TIMEOUT)
    connection._create_connection = _public_connection
    try:
        connection.connect()
        sock = connection.sock
        # A page that answers drop by drop never reaches the socket's own timeout.
        watchdog = threading.Timer(TOTAL_TIMEOUT, _shut, (sock,))
        watchdog.daemon = True
        watchdog.start()
        try:
            path = urlunsplit(('', '', parts.path or '/', parts.query, ''))
            connection.request('GET', path, headers={
                'User-Agent': 'Mozilla/5.0 (compatible; link preview)', 'Accept': 'text/html', 'Connection': 'close',
                'Accept-Encoding': 'identity'})
            response = connection.getresponse()
            is_html = 'html' in (response.headers.get('Content-Type') or '')
            body = response.read(MAX_BYTES) if response.status == 200 and is_html else b''
            return response.status, response.headers, body
        finally:
            watchdog.cancel()
    finally:
        connection.close()


def _shut(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass  # Already closed.


def read_public_page(url):
    """{'title', 'date'} of the page (a date as written: aware or naive datetime, or False). Empty
    when it cannot be read, never an error; NotPublicAddress when it, or where it redirects to, is
    not public."""
    try:
        for _hop in range(MAX_REDIRECTS + 1):
            status, headers, body = _request(url)
            if status not in (301, 302, 303, 307, 308) or not headers.get('Location'):
                return _parse(body, headers.get_content_charset()) if body else dict(NOT_FOUND)
            url = urljoin(url, headers['Location'])
    except NotPublicAddress:
        raise
    except (OSError, ValueError, http.client.HTTPException, lxml.etree.LxmlError) as error:
        _logger.info("Erasmus+ diffusion: a link could not be read (%s).", type(error).__name__)
    return dict(NOT_FOUND)


def _parse(body, charset=None):
    try:
        text = body.decode(charset or 'utf-8', 'replace')
    except LookupError:  # A charset that does not exist.
        text = body.decode('utf-8', 'replace')
    page = lxml.html.document_fromstring(text.encode(), parser=lxml.html.HTMLParser(encoding='utf-8'))
    titles = page.xpath("//meta[@property='og:title']/@content") + page.xpath('//title/text()')
    # The centre's website escapes it twice (&amp;#x27;).
    title = ' '.join(html.unescape(next((title for title in titles if title.strip()), '')).split())
    dates = [value for path in DATE_PATHS[:-2] for value in page.xpath(path)]
    dates += [value for script in page.xpath("//script[@type='application/ld+json']/text()")
              for value in _json_dates(script)]
    dates += [value for path in DATE_PATHS[-2:] for value in page.xpath(path)]
    return {'title': title[:200], 'date': next((date for date in map(_to_datetime, dates) if date), False)}


def _json_dates(script):
    try:
        data = json.loads(script)
    except ValueError:
        return []
    nodes = data if isinstance(data, list) else data.get('@graph', [data]) if isinstance(data, dict) else []
    return [node['datePublished'] for node in nodes
            if isinstance(node, dict) and isinstance(node.get('datePublished'), str)]


def _to_datetime(value):
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        return False
