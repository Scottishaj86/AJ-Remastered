import argparse, io, pathlib, re, shutil, zipfile, xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parent
PACKAGE='com.ajmedia.remastered.cinema'
SKIN='skin.ajremastered'

def prepare():
    p=pathlib.Path('version.txt'); s=p.read_text()
    for key,value in [('APP_PACKAGE',PACKAGE),('APP_NAME','AJRemasteredCinema')]:
        s,n=re.subn(r'^'+key+r'\s+[^\r\n]+',key+' '+value,s,flags=re.M)
        if n!=1: raise ValueError(f'{key}: expected exactly one declaration, found {n}')
    p.write_text(s)
    print('Source identity:',PACKAGE)

def payload():
    return zipfile.ZipFile(io.BytesIO(b''.join((ROOT/f'payload.part{i}').read_bytes() for i in (1,2))))

def pack(src,dst):
    with payload() as p, zipfile.ZipFile(src) as z, zipfile.ZipFile(dst,'w',allowZip64=True) as out:
        names=set(z.namelist()); expected={n[4:] for n in p.namelist() if n.startswith('art/') and not n.endswith('/')}
        if not expected or not expected <= names: raise ValueError(f'Artwork resources missing from base APK: {expected-names}')
        settings='assets/system/settings/settings.xml'; manifest='assets/system/addon-manifest.xml'
        s=z.read(settings); s,n=re.subn(rb'(<setting\b[^>]*\bid="lookandfeel.skin"[^>]*>\s*(?:(?!</setting>).)*?<default>)[^<]+(</default>)',lambda m:m[1]+SKIN.encode()+m[2],s,count=1,flags=re.S)
        if n!=1: raise ValueError('Cannot locate default skin setting')
        ET.fromstring(s)
        m=z.read(manifest); tree=ET.fromstring(m)
        if not any(x.text==SKIN for x in tree.findall('addon')): m=m.replace(b'</addons>',b'  <addon>skin.ajremastered</addon>\n</addons>')
        ET.fromstring(m)
        changes={settings:s,manifest:m,**{n:p.read('art/'+n) for n in expected}}
        for item in z.infolist():
            n=item.filename
            if n.startswith('assets/addons/'+SKIN+'/'): continue
            if re.match(r'^META-INF/(?:MANIFEST\.MF|[^/]+\.(?:SF|RSA|DSA|EC))$',n,re.I): continue
            out.writestr(item,changes[n] if n in changes else z.read(item))
        for n in p.namelist():
            if n.startswith(SKIN+'/') and not n.endswith('/'):
                out.writestr('assets/addons/'+n,p.read(n),compress_type=zipfile.ZIP_DEFLATED)
    verify(dst)

def verify(path):
    with payload() as p,zipfile.ZipFile(path) as z:
        if z.testzip(): raise ValueError('ZIP integrity failure')
        names=set(z.namelist()); prefix='assets/addons/'+SKIN+'/'
        required=[n for n in p.namelist() if n.startswith(SKIN+'/') and not n.endswith('/')]
        for n in required:
            if z.read('assets/addons/'+n)!=p.read(n): raise ValueError('Skin mismatch: '+n)
        for n in p.namelist():
            if n.startswith('art/') and not n.endswith('/') and z.read(n[4:])!=p.read(n): raise ValueError('Artwork mismatch: '+n)
        a=ET.fromstring(z.read(prefix+'addon.xml')); assert a.attrib['version']=='4.0.7'
        root=ET.fromstring(z.read('assets/system/settings/settings.xml'))
        assert any(x.attrib.get('id')=='lookandfeel.skin' and x.findtext('default')==SKIN for x in root.iter('setting'))
        assert any(x.text==SKIN for x in ET.fromstring(z.read('assets/system/addon-manifest.xml')).findall('addon'))
        assert any(n.startswith('lib/arm64-v8a/') and n.endswith('.so') for n in names)
        print('Verified:',len(required),'skin files;',sum(n.endswith('.gif') for n in required),'animated GIFs; custom artwork; default skin; ARM64')

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('action',choices=['prepare','pack','verify']);a.add_argument('paths',nargs='*');v=a.parse_args()
    if v.action=='prepare': prepare()
    elif v.action=='pack': pack(*v.paths)
    else: verify(*v.paths)
