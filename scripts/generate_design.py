"""Genera CAD, planos y materiales de la Rev A preliminar. Unidades: mm."""
from pathlib import Path
import csv
import math
import json
import cadquery as cq
import ezdxf
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A3, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / 'docs'
CAD = DOC / 'cad'
PDF = DOC / 'planos'
CAD.mkdir(parents=True, exist_ok=True)
PDF.mkdir(parents=True, exist_ok=True)

PARTS = []
BASE = (0.32, 0.39, 0.45)
MOVING = (0.63, 0.70, 0.76)
CELL = (0.14, 0.52, 0.62)
STOP = (0.71, 0.48, 0.19)


def add(code, name, shape, xyz, color, size, group, material='Acero', outline=None):
    PARTS.append(dict(code=code, name=name, shape=shape.translate(xyz), xyz=xyz,
                      color=color, size=size, group=group, material=material, outline=outline))


def box(code, name, size, xyz, color, group, material='Acero'):
    add(code, name, cq.Workplane('XY').box(*size), xyz, color, size, group, material)


def tube(code, length, section, thickness, axis, xyz, color, group):
    dims = (length, section, section) if axis == 'x' else (section, length, section)
    inner = (length + 2, section - 2*thickness, section - 2*thickness) if axis == 'x' else (section - 2*thickness, length + 2, section - 2*thickness)
    shape = cq.Workplane('XY').box(*dims).cut(cq.Workplane('XY').box(*inner))
    add(code, f'Tubo {section}x{section}x{thickness}, L={length}', shape, xyz, color, dims, group)


def make_parts():
    box('M01', 'Plancha superior 450x450x4', (450,450,4), (0,0,135), MOVING, 7)
    for y in [-162.5,162.5]: tube('M02',350,25,2,'x',(0,y,120.5),MOVING,6)
    for x in [-162.5,162.5]: tube('M03',300,25,2,'y',(x,0,120.5),MOVING,6)
    box('M04','Portaplataforma 350x60x8',(350,60,8),(0,0,104),MOVING,5)
    box('M05','Separador movil 44x33x6',(44,33,6),(0,1,97),MOVING,4)
    box('C01','Celda 150 kg: envolvente',(44,150,40),(0,59.5,74),CELL,3,'Comprado - aluminio')
    box('M06','Separador fijo 44x33x6',(44,33,6),(0,118,51),BASE,2)
    box('M07','Placa fija 80x60x8',(80,60,8),(0,119,44),BASE,2)
    for y in [-235,235]: tube('M08',500,30,2,'x',(0,y,25),BASE,1)
    for x in [-235,235]: tube('M09',440,30,2,'y',(x,0,25),BASE,1)
    tube('M09',440,30,2,'x',(0,119,25),BASE,1)
    for x in [-200,200]:
        for sign in [-1,1]:
            y = 210 * sign
            shape=cq.Workplane('XY').box(50,80,6).faces('>Z').workplane().center(0,-10*sign).hole(11)
            add('M10','Lengueta tope 50x80x6, agujero 11',shape,(x,y,43),BASE,(50,80,6),1)
            # Topes retirados: posicion ilustrativa, no holgura de servicio.
            stop=cq.Workplane('XY').circle(5).extrude(100).translate((x,200*sign,25))
            PARTS.append(dict(code='C02',name='Tope M10x100 simplificado',shape=stop,
                              xyz=(x,200*sign,75),size=(10,10,100),color=STOP,group=1,material='Comprado'))
    for x in [-235,235]:
        for y in [-235,235]: box('C03','Apoyo 40x40x10 orientativo',(40,40,10),(x,y,5),BASE,0,'Comprado')


def export_cad():
    assy=cq.Assembly(name='Medidor_Gas_Rev_A_PRELIMINAR')
    for i,p in enumerate(PARTS):
        assert p['shape'].val().isValid(), p['name']
        assy.add(p['shape'],name=f"{p['code']}_{i:02d}",color=cq.Color(*p['color']))
    assy.export(str(CAD/'Medidor_Gas_Ensamble_Rev_A.step'))
    # STEP separado de piezas planas sin patrones de celda.
    steel=[p['shape'].val() for p in PARTS if p['material']=='Acero']
    summary={'revision':'A - preliminar', 'units':'mm', 'assembly_body_count':len(PARTS),
             'max_platform_mm':[450,450], 'base_frame_mm':[500,500],
             'overall_with_feet_mm':[510,510,137],
             'steel_mass_kg_approx':round(sum(s.Volume() for s in steel)*7.85e-6,3),
             'moving_steel_mass_kg_approx':round(sum(p['shape'].val().Volume() for p in PARTS if p['material']=='Acero' and p['group']>=4)*7.85e-6,3),
             'cell_model':'reference envelope only; mounting interfaces not released',
             'structural_load_rating':'not validated'}
    (DOC/'Geometria_Rev_A.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return summary


FLATS=[('M01',450,450,4,1,False),('M04',350,60,8,1,False),('M05',44,33,6,1,False),
       ('M06',44,33,6,1,False),('M07',80,60,8,1,False),('M10',50,80,6,4,True)]


def export_dxf():
    doc=ezdxf.new('R2010')
    doc.units=4
    for name,color in [('CUT',7),('REFERENCE',3),('NOTES',2)]:
        doc.layers.new(name,dxfattribs={'color':color})
    m=doc.modelspace()
    x=0
    for code,w,h,t,q,hole in FLATS:
        m.add_lwpolyline([(x,0),(x+w,0),(x+w,h),(x,h)],close=True,dxfattribs={'layer':'CUT'})
        if hole:
            m.add_circle((x+25,30),5.5,dxfattribs={'layer':'CUT'})
        m.add_text(f'{code} - {w}x{h}x{t} mm - Qty {q}',height=9,dxfattribs={'layer':'NOTES'}).set_placement((x,h+25))
        if code in ('M04','M05','M06','M07'):
            m.add_text('BLANK: cell holes pending',height=7,dxfattribs={'layer':'NOTES'}).set_placement((x,-20))
        x+=w+100
    m.add_text('REV A PRELIMINARY - NOT RELEASED FOR FABRICATION - UNITS mm',height=12,dxfattribs={'layer':'NOTES'}).set_placement((0,-70))
    m.add_text('One contour per part type, not a nesting layout. Duplicate by Qty; allow kerf.',height=9,dxfattribs={'layer':'NOTES'}).set_placement((0,-95))
    doc.saveas(CAD/'Medidor_Gas_Piezas_Planas_Rev_A.dxf')


BOM=[
 ('M01','Plancha superior','Acero 450x450x4 mm',1,'pieza','Sin perforaciones; revisar rigidez y soldadura'),
 ('M02','Larguero movil','Tubo 25x25x2 mm, L=350',2,'pieza','Corte recto'),
 ('M03','Travesano movil','Tubo 25x25x2 mm, L=300',2,'pieza','Corte recto; bastidor exterior 350x350'),
 ('M04','Portaplataforma','Placa 350x60x8 mm',1,'pieza','Patron de celda pendiente'),
 ('M05','Separador movil','Placa 44x33x6 mm',1,'pieza','Patron pendiente; verificar extremo movil'),
 ('M06','Separador fijo','Placa 44x33x6 mm',1,'pieza','Patron pendiente; verificar extremo fijo'),
 ('M07','Soporte fijo de celda','Placa 80x60x8 mm',1,'pieza','Patron de celda pendiente'),
 ('M08','Larguero base','Tubo 30x30x2 mm, L=500',2,'pieza','Corte recto'),
 ('M09','Travesano base','Tubo 30x30x2 mm, L=440',3,'pieza','2 perimetrales y 1 interior'),
 ('M10','Lengueta de tope','Placa 50x80x6 mm; 1 agujero 11',4,'pieza','Revisar posicion antes de soldar'),
 ('C01','Celda de carga','Zemic L6E3 150 kg de referencia',1,'pieza','Confirmar ficha, excitacion, revision, montaje y precio'),
 ('C02','Tornillo tope','M10x100 orientativo',4,'pieza','Holgura y largo finales pendientes'),
 ('C02a','Tuerca para tope','M10',8,'pieza','2 por tope; revisar metodo de fijacion'),
 ('C02b','Arandela para tope','M10',8,'pieza','Segun detalle final de fijacion'),
 ('C03','Apoyo de base','40x40x10 orientativo',4,'pieza','Material, retencion y carga admisible por definir'),
 ('C04','Fijacion de celda','M8 segun ficha de referencia',8,'pieza','Longitud, calidad y torque sujetos a ficha y apilamiento reales'),
 ('E01','Controlador','ESP32 DevKit clasico, Wi-Fi 2.4 GHz',1,'pieza','Confirmar modelo y regulador'),
 ('E02','Conversor de pesaje','HX711 con VCC/VDD separados o equivalente compatible',1,'pieza','Confirmar E+ real compatible con excitacion de la celda'),
 ('E03','Alimentacion','Fuente USB regulada 5 V; corriente segun conjunto',1,'pieza','Ubicar fuente fuera de zona peligrosa; adaptador conforme para su uso'),
 ('E04','Caja electronica','ABS/PC, minimo orientativo 160x100x60 mm',1,'pieza','Dimensiones y grado ambiental segun lugar; no equivale a Ex'),
 ('E05','Prensaestopa de celda','Apto para cable real del sensor',1,'pieza','Confirmar diametro exterior y proteccion'),
 ('E06','Cableado y terminales','Kit de conductores, conectores y separadores PCB',1,'kit','Cable de senal apantallado segun fabricante'),
 ('E07','Cable USB','Compatible con ESP32 y fuente',1,'pieza','Ruta protegida del movimiento'),
 ('S01','Servicio receptor','Python en equipo encendido o alojamiento',1,'servicio compartido','Puede servir a las cinco unidades; alojamiento pendiente'),
 ('S02','Cuentas de avisos','Bot Telegram y cuenta SMTP',1,'configuracion compartida','Destinatarios separados por medidor; servicio no incluido'),
 ('F01','Terminacion','Proteccion anticorrosiva',1,'kit','Cantidad segun aplicacion; no pintar apoyos de precision'),
]


def export_bom():
    with (DOC/'Materiales_Rev_A.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';')
        w.writerow(['Codigo','Descripcion','Especificacion','Cantidad_1','Cantidad_5','Unidad','Observacion'])
        for code,name,spec,q,unit,note in BOM:
            w.writerow([code,name,spec,q,q if code.startswith('S') else q*5,unit,note])
    cuts=[('M01','Plancha','450x450',4,1),('M04','Plancha','350x60',8,1),
          ('M05','Plancha','44x33',6,1),('M06','Plancha','44x33',6,1),
          ('M07','Plancha','80x60',8,1),('M10','Plancha','50x80',6,4),
          ('M02','Tubo 25x25x2','350',2,2),('M03','Tubo 25x25x2','300',2,2),
          ('M08','Tubo 30x30x2','500',2,2),('M09','Tubo 30x30x2','440',2,3)]
    with (DOC/'Cortes_Rev_A.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f,delimiter=';')
        w.writerow(['Codigo','Material','Largo_o_contorno_mm','Espesor_mm','Cantidad_1','Cantidad_5','Nota'])
        for code,material,dims,t,q in cuts:
            w.writerow([code,material,dims,t,q,q*5,'Cotas nominales sin kerf; revisar Rev A antes de fabricar'])


W,H=landscape(A3)
NAVY=(.10,.17,.24)
BLUE=(.10,.42,.55)
GRAY=(.42,.46,.49)
LIGHT=(.92,.94,.95)
FONT='Helvetica'
BOLD='Helvetica-Bold'
for name,file in [('D','DejaVuSans.ttf'),('DB','DejaVuSans-Bold.ttf')]:
    path=Path('/usr/share/fonts/truetype/dejavu')/file
    if path.exists(): pdfmetrics.registerFont(TTFont(name,str(path)))
if 'D' in pdfmetrics.getRegisteredFontNames(): FONT,BOLD='D','DB'


def text(c,x,y,s,size=10,bold=False,color=NAVY):
    c.setFillColorRGB(*color);c.setFont(BOLD if bold else FONT,size);c.drawString(x,y,str(s))


def paragraph(c,x,y,s,width,size=10,leading=15):
    lines=[]; line=''
    for word in s.split():
        candidate=(line+' '+word).strip()
        if pdfmetrics.stringWidth(candidate,FONT,size)>width and line:
            lines.append(line);line=word
        else:line=candidate
    if line:lines.append(line)
    for line in lines: text(c,x,y,line,size); y-=leading
    return y


def page(c,n,title,subtitle):
    c.setFillColorRGB(*NAVY);c.rect(0,H-78,W,78,fill=1,stroke=0)
    text(c,38,H-34,'MEDIDOR DE GAS | PROTOTIPO FAMILIAR',17,True,(1,1,1))
    text(c,38,H-60,title,12,False,(.78,.88,.93))
    text(c,W-240,H-37,f'PL-{n:02d} / REV A',13,True,(1,1,1))
    text(c,38,H-100,subtitle,9,color=GRAY)
    c.setStrokeColorRGB(*GRAY);c.line(35,44,W-35,44)
    text(c,38,26,'PRELIMINAR - NO LIBERADO PARA FABRICACION | Unidades mm | 20-12-2026',9,color=GRAY)
    text(c,W-195,26,f'Proyecto Javier Araya | {n}/6',9,color=GRAY)


def dimh(c,x1,x2,y0,y,label):
    c.setStrokeColorRGB(*GRAY);c.setLineWidth(.5)
    c.line(x1,y0,x1,y+5);c.line(x2,y0,x2,y+5);c.line(x1,y,x2,y)
    for x in [x1,x2]: c.line(x-3,y-3,x+3,y+3)
    c.setFillColorRGB(1,1,1);c.rect((x1+x2)/2-25,y-1,50,13,fill=1,stroke=0)
    text(c,(x1+x2)/2-20,y+2,label,9)


def dimv(c,x0,x,y1,y2,label):
    c.setStrokeColorRGB(*GRAY);c.setLineWidth(.5)
    c.line(x0,y1,x+5,y1);c.line(x0,y2,x+5,y2);c.line(x,y1,x,y2)
    for y in [y1,y2]: c.line(x-3,y-3,x+3,y+3)
    c.saveState();c.translate(x-5,(y1+y2)/2);c.rotate(90);text(c,-12,0,label,9);c.restoreState()


def faces(p,explode=False):
    x,y,z=p['xyz'];a,b,d=p['size']
    if explode:z+=p['group']*95
    x0,x1=x-a/2,x+a/2;y0,y1=y-b/2,y+b/2;z0,z1=z-d/2,z+d/2
    return [([(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)],1.0),
            ([(x0,y0,z0),(x1,y0,z0),(x1,y0,z1),(x0,y0,z1)],.82),
            ([(x0,y0,z0),(x0,y1,z0),(x0,y1,z1),(x0,y0,z1)],.68)]


def iso(c,parts,ox,oy,scale,explode=False):
    def proj(pt):
        x,y,z=pt
        slope=.22 if explode else .5
        return ox+(x-y)*.866*scale,oy+((x+y)*slope+z)*scale
    fs=[]
    for p in parts:
        for points,shade in faces(p,explode):
            depth=sum(-t[0]-t[1]+t[2] for t in points)/4
            z_layer=p['xyz'][2] + (p['group']*95 if explode else 0)
            fs.append(((z_layer,depth),points,p,shade))
    # Ensamble estratificado: dibujar piezas inferiores primero; vista desde (-x,-y,+z).
    for _,points,p,shade in sorted(fs,key=lambda item:item[0]):
        coords=[proj(v) for v in points]
        path=c.beginPath();path.moveTo(*coords[0])
        for q in coords[1:]:path.lineTo(*q)
        path.close();c.setFillColorRGB(*(min(1,k*shade+.06) for k in p['color']))
        c.setStrokeColorRGB(.18,.23,.27);c.setLineWidth(.45);c.drawPath(path,fill=1,stroke=1)
    return proj


def table(c,x,y,width,columns,rows,row_h=25,font=9):
    total=sum(columns)
    widths=[v/total*width for v in columns]
    for i,row in enumerate(rows):
        c.setFillColorRGB(*(NAVY if i==0 else LIGHT if i%2 else (1,1,1)))
        c.rect(x,y-row_h,width,row_h,fill=1,stroke=0)
        xx=x
        for item,ww in zip(row,widths):
            text(c,xx+7,y-row_h+8,item,font,i==0,(1,1,1) if i==0 else NAVY);xx+=ww
        y-=row_h
    return y


def views(c):
    s=.52;ox,oy=250,470
    def rect(x,y,w,h,fill=None,dashed=False):
        c.setStrokeColorRGB(*GRAY);c.setLineWidth(.7);c.setDash(4,3) if dashed else c.setDash()
        if fill:c.setFillColorRGB(*fill)
        c.rect(ox+x*s,oy+y*s,w*s,h*s,fill=bool(fill),stroke=1);c.setDash()
    text(c,95,658,'PLANTA',12,True)
    rect(-250,-250,500,500,BASE)
    rect(-220,-220,440,440,(1,1,1))
    rect(-225,-225,450,450,(.96,.97,.98))
    # Huellas de referencia del fabricante, no ajuste dimensional de aro.
    c.setStrokeColorRGB(*BLUE);c.setDash(5,3)
    c.circle(ox,oy,190*s,stroke=1,fill=0)
    c.setDash(2,3);c.circle(ox,oy,170*s,stroke=1,fill=0);c.setDash()
    text(c,ox-80,oy+4,'Cuerpo ref. Ø380',9)
    text(c,ox-80,oy-12,'Base ref. Ø340*',9)
    dimh(c,ox-250*s,ox+250*s,oy-250*s,oy-250*s-35,'500')
    dimh(c,ox-225*s,ox+225*s,oy+225*s,oy+225*s+25,'450')
    dimv(c,ox-250*s,ox-250*s-35,oy-250*s,oy+250*s,'500')
    # Frontal XZ
    text(c,95,258,'FRONTAL',12,True)
    fx,fy=250,128
    for p in sorted(PARTS,key=lambda p:p['xyz'][1],reverse=True):
        x,y,z=p['xyz'];a,b,d=p['size']
        c.setFillColorRGB(*p['color']);c.setStrokeColorRGB(*GRAY);c.setLineWidth(.5)
        c.rect(fx+(x-a/2)*s,fy+(z-d/2)*s,a*s,d*s,fill=1,stroke=1)
    dimh(c,fx-250*s,fx+250*s,fy,fy-28,'500 bastidor')
    dimv(c,fx-255*s,fx-255*s-25,fy,fy+137*s,'137')
    # Lateral YZ
    text(c,650,258,'LATERAL',12,True)
    lx,ly=815,128
    for p in sorted(PARTS,key=lambda p:p['xyz'][0],reverse=True):
        x,y,z=p['xyz'];a,b,d=p['size']
        c.setFillColorRGB(*p['color']);c.setStrokeColorRGB(*GRAY);c.setLineWidth(.5)
        c.rect(lx+(y-b/2)*s,ly+(z-d/2)*s,b*s,d*s,fill=1,stroke=1)
    dimh(c,lx-250*s,lx+250*s,ly,ly-28,'500 bastidor')
    dimh(c,lx-250*s,lx+119*s,ly+40*s,ly+115,'369 eje travesano')
    table(c,590,620,530,[1.3,1.2],[['Cota','Valor'],['Plataforma movil','450 x 450 x 4'],['Bastidor fijo','500 x 500'],['Huella con apoyos','510 x 510'],['Altura geometrica','137'],['Envolvente de celda','150 x 44 x 40'],['Eje del apoyo fijo','y = +119 desde centro']],27,10)
    paragraph(c,590,365,'* Diametro de base publicado por Metrain, aproximado. No confundir con diametro del cuerpo ni tomarlo como tolerancia verificada de NCh78. Medir apoyo real antes de fabricar.',520,10)


def generate_pdf(summary):
    c=canvas.Canvas(str(PDF/'Medidor_Gas_Planos_Rev_A.pdf'),pagesize=(W,H))
    c.setTitle('Medidor de gas - Planos preliminares Rev A')
    c.setAuthor('Proyecto Javier Araya')
    page(c,1,'Bases de diseno y conjunto','Una muestra para validar; lote posterior de cinco. Plataforma para cilindros de 45 / 15 / 11 / 5 kg.')
    iso(c,PARTS,355,325,.66)
    text(c,80,150,'CONJUNTO - VISTA ISOMETRICA',12,True)
    paragraph(c,80,126,'Modelo geometrico del ensamble. Celda y topes representados por envolventes; tornillos de fijacion de la celda no incluidos en el CAD.',520,10)
    y=655
    for title,body in [
      ('Objetivo','Estimar masa de GLP mediante peso total menos tara. Enviar avisos al 20 % y 10 % por Telegram y correo a los destinatarios configurados.'),
      ('Referencia de mayor tamano','Cilindro de 45 kg: cuerpo Ø380, altura 1200 y masa llena de 76 a 80 kg, segun Abastible. Base Ø340 aproximada publicada por Metrain.'),
      ('Seleccion preliminar','Celda single-point de 150 kg; referencia L6E3. Plataforma de 450 x 450, maximo recomendado en su ficha. Verificar interfaz y excitacion antes de comprar.'),
      ('Masa movil calculada por geometria',f"Acero movil estimado: {summary['moving_steel_mass_kg_approx']:.2f} kg. Con cilindro de 80 kg: {80+summary['moving_steel_mass_kg_approx']:.2f} kg antes de accesorios. No es una capacidad certificada del ensamble."),
      ('Estado del proyecto','No hay ensayo estructural ni fisico. Pendientes: aro real, ubicacion, uniones, agujeros de celda, retencion y ajuste de topes. Primero validar con masas conocidas.')]:
        text(c,730,y,title,11,True);y=paragraph(c,730,y-22,body,395,10)-23
    c.showPage()
    page(c,2,'PL-02 | Vistas y cotas generales','Dibujo reducido: imprimir en A3. Mandan las cotas. Origen mecanico: centro del bastidor fijo; frente y=-250.')
    views(c);c.showPage()
    page(c,3,'PL-03 | Despiece y trayectoria de carga','Cilindro -> plancha -> bastidor movil -> portaplataforma -> celda -> bastidor fijo -> piso.')
    proj=iso(c,PARTS,350,170,.55,True)
    groups=[(7,'M01 - Plancha 450 x 450 x 4'),(6,'M02/M03 - Bastidor movil 350 x 350'),
            (5,'M04 - Portaplataforma 350 x 60 x 8'),(4,'M05 - Separador movil 44 x 33 x 6'),
            (3,'C01 - Celda de referencia 150 kg'),(2,'M06/M07 - Separador y soporte fijo'),
            (1,'M08/M09/M10 - Base fija y topes'),(0,'C03 - Cuatro apoyos')]
    for i,(g,label) in enumerate(groups):
        y=660-i*53
        text(c,760,y,label,10,True)
        paragraph(c,760,y-17,'Ver materiales. Interfaz de celda pendiente.' if g in (2,3,4,5) else 'Posicion explotada; no representa una holgura.',360,9)
    paragraph(c,70,80,'Las piezas moviles deben quedar libres respecto de la base. Los topes se muestran retirados, no ajustados. La carga normal solo debe transmitirse por la celda.',1020,10)
    c.showPage()
    page(c,4,'PL-04 | Piezas planas y cotas de corte','Contornos en DXF a escala 1:1 en mm. Una pieza por tipo; duplicar segun cantidad. Los patrones de celda no estan liberados.')
    placements=[(65,350,.63),(455,575,.75),(460,365,2.0),(690,365,2.0),(905,355,1.6),(470,145,1.6)]
    # Order: M01, M04, M05, M06, M07, M10
    for (code,w,h,t,q,hole),(x,y,s) in zip(FLATS,placements):
        c.setFillColorRGB(*LIGHT);c.setStrokeColorRGB(*NAVY);c.setLineWidth(.8)
        c.rect(x,y,w*s,h*s,fill=1,stroke=1)
        if hole:c.circle(x+25*s,y+30*s,5.5*s,stroke=1,fill=0)
        text(c,x,y+h*s+30,f'{code} | {q} pza | e={t}',11,True)
        dimh(c,x,x+w*s,y,y-24,str(w))
        dimv(c,x,x-23,y,y+h*s,str(h))
        if code in ('M04','M05','M06','M07'):
            text(c,x,y-48,'Pieza en blanco: taladros pendientes',8,color=GRAY)
        if hole:
            text(c,x+115,y+85,'Agujero Ø11',10)
            text(c,x+115,y+65,'Centro: x=25, y=30',10)
            text(c,x+115,y+45,'Desde esquina inferior izquierda',9)
    paragraph(c,65,220,'M01: sin taladros definidos. Bordes sin rebabas. La rigidez, planitud y uniones se revisan antes de fabricar. Sin tolerancia general liberada.',285,10)
    paragraph(c,760,165,'No copiar los agujeros de otra celda por similitud de nombre. Confirmar version, cara de fijacion, profundidad y tornillos en la ficha de la pieza comprada.',350,10)
    c.showPage()
    page(c,5,'PL-05 | Perfiles, materiales y montaje','Cantidades netas para una muestra y para cinco equipos totales. Considerar kerf, merma y presentacion comercial por separado.')
    rows=[['Codigo','Perfil / pieza','Largo / contorno','1 equipo','5 equipos'],
          ['M08','Tubo 30x30x2','500',2,10],['M09','Tubo 30x30x2','440',3,15],
          ['M02','Tubo 25x25x2','350',2,10],['M03','Tubo 25x25x2','300',2,10],
          ['M01','Plancha e4','450 x 450',1,5],['M04','Plancha e8','350 x 60',1,5],
          ['M07','Plancha e8','80 x 60',1,5],['M05/M06','Plancha e6','44 x 33',2,10],
          ['M10','Plancha e6','50 x 80',4,20],['C01','Celda L6E3 de referencia','150 kg',1,5],
          ['C02','Tope y 2 tuercas','M10x100 orient.',4,20],['C03','Apoyo orientativo','40 x 40 x 10',4,20]]
    table(c,55,680,1080,[.7,1.9,1.7,1,1],rows,31,10)
    text(c,55,235,'Longitudes netas de perfiles',11,True)
    paragraph(c,55,210,'Tubo 30x30x2: 2,32 m por equipo; 11,60 m para cinco. Tubo 25x25x2: 1,30 m por equipo; 6,50 m para cinco. Sin kerf ni desperdicio.',500,10)
    text(c,650,235,'Montaje de la celda',11,True)
    paragraph(c,650,210,'Planos de soportes en blanco. Confirmar patron, tornillos y orientacion segun fabricante. No apoyar sobre la zona flexible. Cerrar soldaduras y retencion lateral en revision de ingenieria.',470,10)
    paragraph(c,55,125,'La lista completa de electronica, conectores, fijaciones y servicios esta en Materiales_Rev_A.csv. No hay precios cotizados ni compras realizadas.',1050,10)
    c.showPage()
    page(c,6,'PL-06 | Conexion electrica funcional','Esquema de banco: no es PCB ni plano certificado de instalacion de gas. ESP32 DevKit clasico; verificar variante comprada.')
    def block(x,y,w,h,title):
        c.setStrokeColorRGB(*NAVY);c.setFillColorRGB(*LIGHT);c.roundRect(x,y,w,h,6,fill=1,stroke=1);text(c,x+14,y+h-26,title,12,True)
    block(55,430,235,235,'Celda de carga')
    block(430,430,240,235,'HX711 compatible')
    block(840,430,280,235,'ESP32 DevKit')
    for i,(a,b) in enumerate([('Excitacion +','E+'),('Excitacion -','E-'),('Senal +','A+'),('Senal -','A-')]):
        y=605-i*38
        text(c,70,y,a,10);text(c,445,y,b,10)
        c.setStrokeColorRGB(*BLUE);c.line(230,y+4,425,y+4)
    for i,(a,b) in enumerate([('DOUT','GPIO25'),('SCK','GPIO26'),('VDD logica','3V3'),('GND','GND')]):
        y=605-i*38
        text(c,560,y,a,10);text(c,855,y,b,10)
        c.line(650,y+4,835,y+4)
    block(55,265,300,90,'Fuente USB regulada 5 V')
    text(c,70,295,'Fuente y partes energizadas: ubicacion a revisar',9)
    block(430,265,690,90,'Avisos: receptor Python en equipo permanente o nube')
    text(c,450,295,'Wi-Fi -> HTTPS -> receptor -> Telegram y correo configurados',10)
    c.line(980,430,980,360)
    text(c,430,400,'VCC analogico: alimentacion segun modulo; medir E+ antes de conectar la celda.',10)
    paragraph(c,55,205,'Punto de compatibilidad pendiente: L6E3 recomienda excitacion de 5 a 12 V. Un modulo HX711 alimentado a 5 V puede tener un regulador que entregue menos en E+. Verificar esquema y medir la salida; seleccionar una placa y alimentacion compatibles. No asumir que cualquier HX711 sirve.',1060,10)
    paragraph(c,55,140,'VDD y entradas del ESP32: 3,3 V. No aplicar 5 V a GPIO. Masas comunes segun esquema del modulo. IP65 no equivale a proteccion Ex. La celda y electronica comunes requieren revisar ubicacion y proteccion para uso junto a GLP; iniciar solo con masas en banco.',1060,10)
    c.save()


def main():
    make_parts()
    summary=export_cad()
    export_dxf();export_bom();generate_pdf(summary)
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
