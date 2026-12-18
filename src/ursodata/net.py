"""HTTPS downloads that trust the same certificates as the computer's browser.

Python's own certificate list doesn't include the extra root certificates that many university,
hospital and company networks (and some antivirus / VPN tools) put in front of the internet, which
gives "CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain". `truststore`
makes Python use the system store instead (macOS Keychain, Windows certificate store, Linux CA
bundle), so whatever the browser trusts works here too. certifi is the fallback."""
from __future__ import annotations
import ssl, urllib.request

_CTX = None


def ssl_context() -> ssl.SSLContext:
    global _CTX
    if _CTX is None:
        try:
            import truststore
            _CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        except Exception:
            try:
                import certifi
                _CTX = ssl.create_default_context(cafile=certifi.where())
            except Exception:
                _CTX = ssl.create_default_context()
    return _CTX


def urlopen(url, timeout=None):
    """urllib.request.urlopen with the system certificate store. url may be a str or a Request."""
    kw = {} if timeout is None else {"timeout": timeout}
    if str(getattr(url, "full_url", url)).startswith("https"):
        kw["context"] = ssl_context()
    try:
        return urllib.request.urlopen(url, **kw)
    except urllib.error.URLError as e:
        if "CERTIFICATE_VERIFY_FAILED" in str(e):
            raise urllib.error.URLError(
                f"{e.reason}. Your network (or a VPN / antivirus tool) replaces the website's security certificate, "
                "and this computer doesn't trust the replacement. Ask your IT team for their root certificate and add "
                "it to the system (on a Mac: Keychain Access → System → set it to Always Trust), then try again.") from e
        raise
