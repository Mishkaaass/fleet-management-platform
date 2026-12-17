"""Ephemeral CA. Never commit, reuse or distribute its signing key."""
import os
from pathlib import Path
import secrets
import subprocess


def run(*args):
    subprocess.run(['openssl',*map(str,args)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)


def generate(root, identities, *, container_lab=False):
    root=Path(root)
    old=os.umask(0o077)
    try:
        run('req','-x509','-newkey','rsa:2048','-nodes','-days','2','-subj','/CN=Fleet ephemeral lab CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign','-keyout',root/'ca.key','-out',root/'ca.crt')
        for ident in identities:
            key=root/(ident+'.key');cert=root/(ident+'.crt');csr=root/(ident+'.csr');ext=root/(ident+'.ext')
            run('req','-new','-newkey','rsa:2048','-nodes','-subj','/CN='+ident,'-keyout',key,'-out',csr)
            is_server=ident=='fleet-controller'
            ext.write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage='+(('serverAuth\nsubjectAltName=DNS:localhost,IP:127.0.0.1' + (',DNS:controller' if container_lab else '') + '\n') if is_server else 'clientAuth\n'))
            run('x509','-req','-in',csr,'-CA',root/'ca.crt','-CAkey',root/'ca.key','-set_serial','0x'+secrets.token_hex(16),'-days','2','-extfile',ext,'-out',cert)
            csr.unlink();ext.unlink()
        # This lab is not an enrollment service; destroy its ephemeral issuer key.
        (root/'ca.key').unlink()
    finally:
        os.umask(old)
