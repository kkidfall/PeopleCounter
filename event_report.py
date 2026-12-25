"""Offline, aggregate-only event reports using the standard library."""
import base64
import csv
import io
from zipfile import ZipFile,ZIP_DEFLATED
from xml.sax.saxutils import escape

from reports import safe


def rows(plan,history):
    yield ['Brand','Event','Period','Local time','In','Out','Passers','Completed','Average seconds',
           'Engaged','Short stays','Staff in','Staff out','Uncertain samples','Incomplete','Moved to staff in','Moved to staff out',
           'Auto excluded in','Auto excluded out','Restored visitor in','Restored visitor out','Recovered in','Recovered out']
    for name,key in [('Day','days'),('15 min','slots')]:
        for stamp,d in sorted(history[key].items()):
            yield [plan['brand'],plan['name'],name,stamp,d['entered'],d['departed'],d['passers'],d['complete'],
                   round(d['seconds']/d['complete'],1) if d['complete'] else '',d['engaged'],d['bounce'],
                   d['staff_in'],d['staff_out'],d['uncertain'],d['incomplete'],d['moved_in'],d['moved_out'],
                   d['auto_in'],d['auto_out'],d['restored_in'],d['restored_out'],d.get('recovered_in',0),d.get('recovered_out',0)]


def excel(data):
    out=io.BytesIO()
    rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
    ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    def relationship(kind,target):
        return (f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{rel}/{kind}" Target="{target}"/></Relationships>')
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>')
        z.writestr('_rels/.rels',relationship('officeDocument','xl/workbook.xml'))
        z.writestr('xl/_rels/workbook.xml.rels',relationship('worksheet','worksheets/sheet1.xml'))
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}" xmlns:r="{rel}"><sheets>'
                   '<sheet name="Foot traffic" sheetId="1" r:id="rId1"/></sheets></workbook>')
        def cell(x):
            if isinstance(x,str):
                return '<c t="inlineStr"><is><t>'+escape(x)+'</t></is></c>'
            return f'<c><v>{x}</v></c>'
        body=''.join('<row>'+''.join(map(cell,row))+'</row>' for row in data)
        z.writestr('xl/worksheets/sheet1.xml',f'<worksheet xmlns="{ns}">'
                   '<cols><col min="1" max="23" width="23" customWidth="1"/></cols>'
                   f'<sheetData>{body}</sheetData></worksheet>')
    return out.getvalue()


def pdf(plan,history):
    def text(x,y,size,s,color='0.08 0.15 0.27'):
        return f'{color} rg BT /F {size} Tf {x} {y} Td <{str(s).encode("cp1252","replace").hex()}> Tj ET\n'
    objects=['<< /Type /Catalog /Pages 2 0 R >>','',
             '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>']
    days=list(history['days'].items())
    pages=[]
    for offset in range(0,max(1,len(days)),20):
        pages.append(f'{len(objects)+1} 0 R')
        body='0.07 0.15 0.28 rg 0 665 612 127 re f\n'
        body+=text(38,754,13,plan['brand'],'0.37 0.93 0.82')
        body+=text(38,711,16,plan['name'],'1 1 1')
        body+=text(38,618,18,'Daily floor traffic')
        cols=[38,142,198,250,327,412,488]
        def line(y,values):
            return ''.join(text(x,y,10,val) for x,val in zip(cols,values))
        body+=line(583,['Date','In','Out','Passers','Avg stay (s)','Engaged','Short stays'])
        if not days:
            body+=text(38,544,12,'No recorded visits')
        for n,(stamp,d) in enumerate(days[offset:offset+20]):
            y=552-22*n
            if n%2==0:
                body+=f'.94 .97 1 rg 30 {y-7} 552 21 re f\n'
            body+=line(y,[stamp,d['entered'],d['departed'],d['passers'],
                          round(d['seconds']/d['complete'],1) if d['complete'] else '—',d['engaged'],d['bounce']])
        body+=text(38,74,10,'Estimated crossings. Dwell and engagement use completed visits only.')
        body+=text(38,55,10,f'Engaged from {plan["engaged"]} s   /   Short stays below {plan["minimum"]} s   /   Page {len(pages)}')
        objects.extend([f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F 3 0 R >> >> /Contents {len(objects)+2} 0 R >>',
                        f'<< /Length {len(body)} >>\nstream\n{body}endstream'])
    objects[1]='<< /Type /Pages /Count %d /Kids [%s] >>'%(len(pages),' '.join(pages))
    result=bytearray(b'%PDF-1.4\n')
    xref=['0000000000 65535 f ']
    for i,obj in enumerate(objects,1):
        xref.append('%010d 00000 n '%len(result))
        result.extend(f'{i} 0 obj\n{obj}\nendobj\n'.encode('ascii'))
    start=len(result)
    result.extend((f'xref\n0 {len(xref)}\n'+'\n'.join(xref)+
                  f'\ntrailer\n<< /Root 1 0 R /Size {len(xref)} >>\nstartxref\n{start}\n%%EOF\n').encode('ascii'))
    return bytes(result)


def export(plan,history,fmt):
    if fmt=='csv':
        out=io.StringIO()
        csv.writer(out).writerows([safe(v) for v in row] for row in rows(plan,history))
        content=out.getvalue()
    elif fmt in ('pdf','xlsx'):
        payload=pdf(plan,history) if fmt=='pdf' else excel(rows(plan,history))
        content=base64.b64encode(payload).decode('ascii')
    else:
        raise ValueError('Choose Excel, CSV or PDF.')
    if len(content)>15000000:
        raise ValueError('This event is too large. Choose a smaller export.')
    return dict(format=fmt,content=content)
