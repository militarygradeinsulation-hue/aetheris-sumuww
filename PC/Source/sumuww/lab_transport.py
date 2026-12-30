"""Transport policy for isolated development profiles.

This is an application-level guard, not an OS sandbox. Use a fresh directory
and a network-isolated test environment for any execution.
"""
from ipaddress import ip_address

LAB_NAME = 'aetheris-lab'  # legacy profile name, retained for compatibility
LAB_NAMES = frozenset((LAB_NAME, 'observatory-lab'))


def require_lab_transport(network, *, allow_lan=False, allow_internet=False,
                          auto_address=False, advertised_endpoint=None,
                          bootstrap_seeds=(), bootstrap_peers=(),
                          bootstrap_manifest=None, dht_enabled=None,
                          privacy_mode='direct'):
    """Reject external connectivity requests before opening sockets or databases."""
    if network not in LAB_NAMES:
        return
    if (allow_lan or allow_internet or auto_address or advertised_endpoint is not None
            or bootstrap_seeds or bootstrap_peers or bootstrap_manifest is not None
            or dht_enabled or privacy_mode != 'direct'):
        raise ValueError('Isolated lab permits direct loopback connections only')


def require_loopback(host):
    """Reject wildcard, DNS, mapped/scoped and non-loopback addresses."""
    if not isinstance(host, str) or '%' in host:
        raise ValueError('Isolated lab requires a numeric loopback address')
    try:
        address = ip_address(host)
    except ValueError:
        raise ValueError('Isolated lab requires a numeric loopback address') from None
    if not address.is_loopback or getattr(address, 'ipv4_mapped', None) is not None:
        raise ValueError('Isolated lab requires a numeric loopback address')
