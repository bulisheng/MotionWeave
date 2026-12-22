"""Original procedural isometric art. Sprites use bottom pivots and two-times supersampling."""
import math
from functools import lru_cache
from random import Random
from PIL import Image,ImageColor,ImageDraw,ImageFilter
from .scene import W,H,N,DX,DY,STEP,PALETTES,cell,project,positions
from studio.rig import decode_image

MARGIN=104

def mix(x,y,t):
    a=ImageColor.getrgb(x) if isinstance(x,str) else x
    b=ImageColor.getrgb(y) if isinstance(y,str) else y
    return tuple(min(255,max(0,round(i*(1-t)+j*t))) for i,j in zip(a,b))[:3]

def tone(c,t):
    return mix(c,"#fff8ce" if t>0 else "#101837",abs(t))

class Plane:
    def __init__(self,w,h,origin=(0,0),ratio=2):
        self.s=ratio
        self.o=origin
        self.size=w,h
        self.im=Image.new("RGBA",(w*ratio,h*ratio))
        self.d=ImageDraw.Draw(self.im)

    def points(self,pts):
        return [(round((self.o[0]+x)*self.s),round((self.o[1]+y)*self.s)) for x,y in pts]
    def poly(self,p,color,border=None,lw=1):
        self.d.polygon(self.points(p),fill=color)
        if border:self.line(p+[p[0]],border,lw)
    def line(self,p,color,lw=1):
        self.d.line(self.points(p),fill=color,width=max(1,round(lw*self.s)),joint="curve")
    def oval(self,x,y,rx,ry,c,edge=None,lw=1):
        self.d.ellipse(self.points([(x-rx,y-ry),(x+rx,y+ry)]),c,edge,width=max(round(lw*self.s),1))
    def block(self,x,y,w,h,c,r=0):
        self.d.rounded_rectangle(self.points([(x,y),(x+w,y+h)]),r*self.s,fill=c)
    def finish(self):
        return self.im.resize(self.size,Image.Resampling.LANCZOS)


def diamond(x,y,w=DX,h=DY):
    return [(x,y-h),(x+w,y),(x,y+h),(x-w,y)]


def iso_box(a,x,y,w,h,height,base,edge=None):
    top=diamond(x,y-height,w,h)
    bottom=diamond(x,y,w,h)
    for i,q in ((2,-.08),(1,-.29)):
        a.poly([top[i],top[i+1],bottom[i+1],bottom[i]],tone(base,q),edge,.9)
    a.poly(top,tone(base,.13),edge,.8)


def sprig(a,x,y,c,s=1):
    for n in (-1,0,1):
        a.poly([(x-1.5*s,y),(x+n*4*s,y-(5-abs(n)*2)*s),(x+1.3*s,y)],c)


def inks(style,theme):
    if not style:return PALETTES[theme]
    medium,bg,fg,a,s=style
    from artroom.layout import luminance
    def pick(x,y,t):return "#%02x%02x%02x"%mix(x,y,t)
    paper,deep=(bg,fg) if luminance(bg)>luminance(fg) else (fg,bg)
    cool=theme=="night"
    snow=theme=="snow"
    return dict(sky=pick(deep,s,.08) if cool else pick(paper,s,.17),horizon=pick(deep,s,.62) if cool else paper,
                ridge=pick(deep,s,.4) if cool else pick(paper,deep,.36),deep=pick(deep,s,.16),
                grass=pick(s,deep,.33) if cool else pick(paper,s,.17 if snow else .52),
                turf=pick(s,deep,.47) if cool else pick(paper,s,.33 if snow else .73),
                rock=pick(s,deep,.49),shadow=pick(deep,s,.14),water=pick(deep,s,.38),
                wave=pick(s,paper,.3),path=pick(a,paper,.40) if cool else pick(paper,a,.19),
                rim=pick(a,deep,.33),red=a,ink=deep,light=paper,leaves=pick(s,a,.17))


def style_of(s):
    guide=s.get("brief")
    return (guide['medium'],*guide['colors']) if guide else ()


def prop_ink(theme,kind,v=0,style=()):
    p=inks(style,theme)
    grass,leaf,ink,red,light=p["grass"],p["leaves"],p["ink"],p["red"],p["light"]
    rock=p["rock"]
    white=theme=="snow"
    night=theme=="night"
    timber="#673d36" if not night else "#412b54"
    if style:timber=mix(ink,p['rim'],.36)
    beam=tone(timber,.23)
    gold=p['red'] if style else '#ffca62'
    roof=mix(ink,"#16766d",.42) if theme in ("jade","snow") else mix(ink,"#874451",.32)
    if night:roof="#354173"
    if style:roof=mix(ink,p['turf'],.36)
    a=Plane(260,310,(130,274))
    rng=Random(534+v*33)
    def pine(x,y,scale):
        a.block(x-4*scale,y-53*scale,8*scale,56*scale,timber,2)
        a.line([(x-2*scale,y-31*scale),(x-2*scale,y)],beam,1.8)
        trunk=mix(ink,"#23866f" if not night else "#227385",.68)
        for j in range(4):
            tw=(32-j*4.9)*scale
            base=y-(12+j*17)*scale
            apex=base-(43-j*2)*scale
            main=mix(trunk,grass,.13+j*.095)
            left=tone(main,.1)
            dark=tone(main,-.29)
            pts=[(x,apex),(x+tw,base-3*scale),(x+tw*.6,base-4*scale),(x+tw*.47,base+4*scale),(x,base+10*scale),(x-tw*.72,base+4*scale),(x-tw*.61,base-2*scale),(x-tw,base-4*scale)]
            a.poly(pts,dark,tone(trunk,-.36),1.25)
            a.poly([pts[0],(x+tw*.43,base-4*scale),(x+tw*.07,base+4*scale),pts[5],pts[6],pts[7]],left)
            a.poly([pts[0],(x-tw*.08,base-7*scale),(x-tw*.5,base+1*scale),pts[7]],tone(main,.29))
            if white:
                a.poly([pts[0],(x+tw*.87,base-7*scale),(x+tw*.32,base-10*scale),(x+tw*.12,base-3*scale),(x-tw*.8,base-8*scale)],"#edfaff")
            for k in range(3):
                px=x+(-.75+.37*k)*tw
                a.line([(px,base-6*scale),(px+3*scale,base-10*scale)],tone(main,.32),1.5)
    def clump(x,y,r,c):
        a.oval(x,y,r,r*.77,tone(c,-.30),tone(ink,-.13),1)
        a.oval(x-2,y-r*.14,r*.93,r*.65,c)
        a.oval(x-r*.32,y-r*.38,r*.57,r*.36,tone(c,.2))
        a.oval(x-r*.48,y-r*.55,r*.21,r*.09,tone(c,.48))
        a.oval(x+2,y-r*.23,1.6,1.1,tone(c,.62))
    def lantern(x,y,s):
        a.line([(x,y-7*s),(x,y+16*s)],gold,1.5)
        a.oval(x,y,7*s,9*s,red,timber,1)
        a.oval(x,y,4*s,8*s,gold)
        a.block(x-2*s,y-6*s,3*s,11*s,light,1)
        a.block(x-5*s,y-9*s,10*s,2.4*s,timber,1)
        a.block(x-4*s,y+7*s,8*s,2.3*s,timber,1)
    def eaves(level,width,hh):
        y=-level
        w=width
        shade=tone(roof,-.4)
        center=(0,y+w*.34)
        pts=[(-w,y-9),(-.78*w,y-5),(-.35*w,y-hh*.42),(0,y-hh),(.38*w,y-hh*.42),(.75*w,y-6),(w,y-9),(.93*w,y+1),center,(-.93*w,y+1)]
        a.poly([(x,j+5) for x,j in pts],timber,tone(timber,-.45),2)
        a.poly(pts,roof,shade,2)
        a.poly([pts[0],pts[1],pts[2],pts[3],center,(-w*.54,y+w*.09)],tone(roof,.16))
        a.poly([pts[3],pts[4],pts[5],pts[6],pts[7],center],tone(roof,-.14))
        for j in range(-7,8):
            u=j/7
            end=(u*w*.91,y+w*(.32-.35*abs(u)))
            a.line([(u*w*.32,y-hh*(1-abs(u)*.55)),(u*w*.61,(end[1]+y-hh*.44)*.5),end],
                   tone(roof,.32 if j<0 else .05),1.5)
        a.line([pts[0],(-.91*w,y+1),center,(.91*w,y+1),pts[6]],gold if not white else "#def4ff",2.6)
        if white:a.line([(-w*.7,y-6),(0,y-hh),(.68*w,y-6)],"#edffff",5)
        for x in (-w,w,0):
            pos=y-10 if x else y+w*.34
            a.oval(x,pos,2.8,2.8,gold)
    def storey(base,w,h):
        iso_box(a,0,-base,w,w*.36,h,"#f9d191" if not night else "#c38961",timber)
        for i in (-1,1):
            for step in (.24,.52,.8):
                x=w*i*step;y=-base+w*.36*(1-step)-h*.65
                a.block(x-5,y-3,10,h*.55,timber,1)
                a.block(x-3.5,y-1,7,h*.43,light if night else "#ffb347",.8)
                a.line([(x,y-2),(x,y+h*.43)],timber,1.2)
            a.line([(0,-base+w*.36-4),(w*i,-base-4)],red,4)
        for x in (-w,0,w):
            y=-base+(0 if x else w*.36)
            a.block(x-2.6,y-h,5.2,h+2,red)
            a.line([(x-1,y-h),(x-1,y)],tone(red,.34),1)
    if kind=="pine":
        pine(0,0,(.8,1.03,1.21)[v%3])
    elif kind in ("bloom","bush"):
        high=kind=="bloom"
        if high:
            a.line([(0,0),(-4,-22),(1,-50)],timber,10)
            for sign in (-1,1):a.line([(0,-21),(sign*14,-32),(sign*21,-54)],timber,4)
        yy=-52 if high else -8
        size=1 if high else .52
        color=leaf if high else mix(ink,grass,.69)
        for k,(x,y,r) in enumerate([(3,4,30),(-24,-2,22),(22,-10,24),(5,-21,27),(-20,-18,21),(-5,-7,17)]):
            clump(x*size,yy+y*size,r*size,tone(color,(k-2)*.03))
        for _ in range(26 if high else 11):
            x=rng.uniform(-35,35)*size
            y=yy+rng.uniform(-28,7)*size
            a.oval(x,y,2.5*size,1.8*size,rng.choice([light,tone(color,.34),gold]))
    elif kind=="stone":
        for x,y,w in ((-9,-1,18),(10,3,12),(4,8,8)):
            c=tone(rock,.22)
            a.poly([(x-w,y),(x-w*.72,y-w*.88),(x+w*.1,y-1.2*w),(x+w*.86,y-w*.75),(x+w,y),(x,y+w*.36)],tone(rock,-.14),ink,.9)
            a.poly([(x-w,y),(x-w*.72,y-w*.88),(x+w*.1,y-1.2*w),(x+w*.24,y-w*.45),(x,y+w*.36)],c)
            a.poly([(x-w*.72,y-w*.88),(x+w*.1,y-1.2*w),(x+w*.86,y-w*.75),(x+w*.24,y-w*.45)],tone(c,.4))
    elif kind in ("house","pagoda"):
        tower=kind=="pagoda"
        iso_box(a,0,0,56,24,10,rock,ink)
        for q in range(3):
            iso_box(a,22+q*5,12+q*2,15,5,8-q*2,tone(rock,.35),ink)
        floor=11
        for j in range(3 if tower else 1):
            w=(43-6*j) if tower else 53
            h=(41 if j==0 else 31)
            storey(floor,w,h)
            if j==0:
                for sx in (-1,1):lantern(sx*(w-1),-floor-h+16,.88)
            floor+=h
            eaves(floor+9,w+21,34 if tower else 46)
            floor+=15
        y=-floor-(28 if tower else 42)
        a.line([(0,y+4),(0,y-24)],timber,3)
        a.oval(0,y-6,5,5,gold,timber,1)
        a.poly([(0,y-29),(-3,y-18),(0,y-14),(3,y-18)],gold,timber,1)
    elif kind=="gate":
        for x in (-31,31):
            iso_box(a,x,1,8,4,7,rock,ink)
            a.block(x-4,-53,8,51,red,1);a.line([(x-2,-51),(x-2,-3)],gold,1.4)
        a.block(-42,-43,84,6,timber,1)
        eaves(59,50,16)
        a.block(-10,-50,20,13,ink,2)
        a.poly(diamond(0,-44,5,4),gold)
        for x in (-20,20):lantern(x,-30,.75)
    elif kind in ("lamp","sign","banner"):
        a.block(-2.5,-55,5,55,timber,1)
        a.line([(-1,-43),(-1,-2)],beam,1.4)
        iso_box(a,0,1,6,3,5,rock,ink)
        if kind=="lamp":
            a.block(-7,-53,25,4,timber)
            a.line([(0,-40),(11,-51)],timber,3)
            a.line([(14,-50),(14,-40)],gold,1)
            lantern(14,-34,1)
        elif kind=="sign":
            a.poly([(-16,-47),(10,-47),(20,-40),(10,-32),(-16,-32)],"#dd9855",timber,2)
            a.line([(-9,-40),(9,-40),(5,-44)],light,2.5)
            a.line([(9,-40),(5,-36)],light,2.5)
        else:
            a.poly([(0,-54),(30,-50),(24,-39),(27,-30),(0,-33)],red,timber,1.4)
            a.poly(diamond(13,-43,4,4),gold)
    elif kind=="windmill":
        iso_box(a,0,-1,40,18,79,"#ffdea4",ink)
        eaves(88,54,42)
        for x in (-21,19):a.block(x-4,-36,10,19,ink,2)
        a.oval(0,-80,8,8,timber)
        for n in range(4):
            theta=(n+.32)*math.pi/2
            c,s=math.cos(theta),math.sin(theta)
            def blade(x,y):
                return x*c-y*s,x*s+y*c-80
            a.poly([blade(8,0),blade(57,0),blade(56,14),blade(18,11)],light,timber,1.6)
            for z in (24,37,50):a.line([blade(z,0),blade(z,12)],beam,1.4)
            a.line([blade(0,0),blade(60,0)],timber,3)
        a.oval(0,-80,6,6,gold,ink,2)
    elif kind=="crystal":
        for x,y,s in ((-10,-4,.8),(10,0,.62),(1,4,1)):
            a.poly([(x,y),(x-10*s,y-26*s),(x,y-51*s),(x+10*s,y-26*s)],"#65edff",ink,1.5)
            a.poly([(x,y),(x,y-51*s),(x+10*s,y-26*s)],"#577cef")
            a.line([(x-5*s,y-20*s),(x,y-42*s)],"#efffff",2)
    elif kind=="pool":
        for x,y in ((-11,3),(8,-3),(0,6)):
            a.oval(x,y,10,4,mix(grass,ink,.32))
            a.oval(x-1,y-1,9,3,grass)
        a.oval(1,1,4,4,"#ffafc5");a.oval(1,0,2,2,light)
    elif kind=="chest":
        iso_box(a,0,-3,22,11,17,red,ink)
        a.block(-19,-24,38,10,timber,5);a.block(-19,-22,38,5,gold,2)
        a.block(-4,-18,8,9,gold,2);a.oval(0,-14,1,2,ink)
    im=a.finish()
    box=im.getbbox()
    return im.crop(box),130-box[0],274-box[1]


@lru_cache(maxsize=180)
def prop(theme,kind,variant=0,style=()):
    return prop_ink(theme,kind,variant if kind in ("pine","bush","bloom") else 0,style)


@lru_cache(maxsize=12)
def background(theme,seed,style=()):
    rng=Random(seed)
    p=inks(style,theme);night=theme=="night"
    w,h=W+2*MARGIN,H+2*MARGIN
    sky=Image.new("RGBA",(w,h))
    brush=ImageDraw.Draw(sky)
    for y in range(h):
        t=min(1,y/(h*.58))
        brush.line((0,y,w,y),mix(p["sky"],p["horizon"],t))
    sx,sy=MARGIN+988,MARGIN+107
    for size in (() if style else (116,88,67,56)):
        brush.ellipse((sx-size,sy-size,sx+size,sy+size),fill=mix(mix(p["sky"],p["horizon"],.4),p["light"],.025+(.25 if size<60 else .04)))
    brush.ellipse((sx-45,sy-45,sx+45,sy+45),fill=p["light"])
    if night:
        for _ in range(20 if style else 205):
            x=rng.randrange(w);y=rng.randrange(0,430);r=rng.uniform(.4,1.6)
            col=mix(p['light'],p['sky'],rng.random()*.8)
            if (x-sx)**2+(y-sy)**2>55**2:brush.ellipse((x-r,y-r,x+r,y+r),fill=col)
    back=Plane(w,h,(MARGIN,MARGIN))
    for idx in range(3):
        tint=mix(p["ridge"],p["deep"],idx*.42)
        if not idx:tint=mix(tint,p["horizon"],.42)
        start=-280
        while start<W+200:
            peak=start+rng.randint(80,165)
            y=rng.randint(35,176)+110*idx+(160 if 850<peak<1010 else 0)
            width=rng.randint(72,215)
            end=peak+width
            face=[(start-180,y+335),(peak-width*.88,y+145),(peak-width*.4,y+65),(peak-width*.19,y+12),(peak,y),
                  (peak+width*.16,y+41),(peak+width*.49,y+121),(end+60,y+263)]
            col=mix(tint,p["horizon"],rng.random()*.13)
            back.poly(face+[(end+60,h),(start-180,h)],col)
            back.poly([face[1],face[2],face[3],face[4],(peak+2,y+61),(peak-width*.38,y+97),(peak-width*.75,y+212)],mix(col,p["horizon"],.20))
            back.poly([face[4],face[5],face[6],(peak+width*.24,y+99),(peak,y+59)],mix(col,p["deep"],.2))
            if theme=='snow':
                back.poly([face[2],face[3],face[4],face[5],(peak,y+29),(peak-15,y+42)],mix(p["horizon"],"white",.6))
            start+=rng.randint(162,287)
    for y in range(316,h,12):
        drift=math.sin(y*.019)*5
        color=mix(p["deep"],p["ridge"],.18+min(.6,(y-316)/850))
        back.line([(-MARGIN,y+drift),(W+MARGIN,y+drift)],color,16)
    clouds=Plane(w,h,(MARGIN,MARGIN))
    for n in range(60):
        cx=rng.randint(-100,W+150)
        cy=rng.choice([rng.randint(98,296),rng.randint(345,H+80)])
        rx=rng.randint(37,166)
        height=rng.uniform(4,20)
        c=mix(p["horizon"],p["ridge"],rng.uniform(.04,.32 if cy<300 else .68))
        cloud=c+(rng.randrange(100,194),)
        clouds.oval(cx,cy,rx,height*.47,cloud)
        for i in (0,1,2):clouds.oval(cx+rng.uniform(-1,1)*rx*.62,cy-i*height*.33,rx*(.25+i*.075),height,cloud)
        clouds.line([(cx-rx*.85,cy+height),(cx+rx*.3,cy+height)],c+(110,),2)
    for i in range(7):
        x=260+i*29
        y=135+math.sin(i*.65)*22
        r=6 if i in (1,4) else 4
        clouds.line([(x-r,y-3),(x,y),(x+r*.6,y-4)],p["ink"],1.9)
    near=Plane(w,h,(MARGIN,MARGIN))
    for i in range(38):
        x=rng.randint(-130,280) if i%2==0 else rng.randint(W-240,W+130)
        y=H+45-rng.randrange(0,108)+max(0,170-min(abs(x),abs(W-x)))*-.51
        r=rng.uniform(55,127)
        shade=mix(p["ink"],p["deep"],.55 if i<19 else .18)
        near.oval(x,y,r,r*.73,shade)
        for j in range(9):
            x1=x+r*math.sin(j*.82)
            y1=y-r*.61+r*.14*math.cos(j*.82)
            near.oval(x1,y1,r*.28,r*.22,tone(shade,.04 if j%2 else .0))
    for i in range(0 if style else 36):
        x=rng.choice([rng.randrange(-30,226),rng.randrange(W-224,W+22)])
        y=H-rng.randrange(48,265)
        near.oval(x,y,2,2,p["light"])
    ridges=back.finish()
    blur=ridges.filter(ImageFilter.GaussianBlur(1.2))
    return dict(sky=sky,peaks=blur,clouds=clouds.finish(),front=near.finish())


def ground(s):
    theme=s['theme'];p=inks(style_of(s),theme)
    grass,rock=p["grass"],p["rock"]
    tiles=s["tiles"]
    tileset=sorted(positions(),key=lambda pt:sum(pt))
    a=Plane(W,H)
    rng=Random(s['seed'])
    def get(i,j):
        return tiles[cell(i,j)] if 0<=i<N and 0<=j<N else {"kind":"void","z":-3}
    for i,j in tileset:
        tile=get(i,j)
        if tile["kind"]=="void":continue
        kind=tile["kind"];z=tile["z"]
        x,y=project(i,j,z)
        pts=diamond(x,y)
        for n,nb in ((2,get(i,j+1)),(1,get(i+1,j))):
            dist=z-nb["z"] if nb["kind"]!="void" else z+3
            if dist<=0:continue
            a0,a1=pts[n:n+2]
            wall=mix(p["shadow"],rock,.34 if n==1 else .77)
            if kind=="water":wall=tone(p["water"],-.08 if n==2 else -.24)
            depth=dist*STEP
            if nb["kind"]=="void":depth+=rng.randrange(6,25)
            for l in range(4):
                r0=l/4;r1=(l+1)/4
                x0,y0=[a0[k]+(a1[k]-a0[k])*r0 for k in (0,1)]
                x1,y1=[a0[k]+(a1[k]-a0[k])*r1 for k in (0,1)]
                c=tone(wall,rng.uniform(-.10,.08))
                dd=depth+ (rng.uniform(-7,5) if nb["kind"]=="void" else 0)
                a.poly([(x0,y0-1),(x1,y1-1),(x1,y1+dd),(x0,y0+dd)],c)
                a.poly([(x0,y0+dd*.56),(x1,y1+dd*.33),(x1,y1+dd),(x0,y0+dd)],tone(c,-.16))
                if nb["kind"]=="void":
                    a.line([(x0+2,y0+5),(x0+2,y0+dd*rng.uniform(.32,.83))],tone(c,.25 if kind=="water" else -.22),1.5)
                if kind=="water":
                    a.line([(x1-3,y1),(x1-3,y1+dd*.66)],p["wave"],2.4)
            lip=p["turf"] if kind=="grass" else p["rim"]
            if kind in ("water","bridge"):lip=p["wave"]
            a.line([a0,a1],tone(lip,-.23),8)
            a.line([a0,a1],lip,4)
        base={"grass":grass,"path":p["path"],"stone":tone(rock,.49),"water":p["water"],"bridge":p["water"]}[kind]
        if kind=="grass":base=mix(grass,p["turf"],rng.uniform(0,.42))
        else:base=tone(base,rng.uniform(-.046,.056))
        a.poly(pts,base)
        if kind=="grass":
            for side,other in enumerate((get(i,j-1),get(i+1,j),get(i,j+1),get(i-1,j))):
                if other["kind"] in ("water","void") or other["z"]<z:
                    a.line([pts[side],pts[(side+1)%4]],tone(grass,.35),1.8)
            for _ in range(7):
                dx=rng.randint(-31,31)
                dy=rng.uniform(-.9,.9)*(16-.45*abs(dx))
                a.oval(x+dx,y+dy,rng.uniform(1,3),.8,tone(base,rng.choice([.19,-.13])))
            if rng.random()<.55:
                sprig(a,x+rng.randint(-17,17),y+rng.randint(-8,6),tone(base,-.21),.9)
            if rng.random()>.72:
                for _ in range(4):a.oval(x+rng.randint(-10,14),y+rng.randint(-6,6),1.7,1.3,rng.choice([p["light"],p["red"],"#fff8e3"]))
        elif kind in ("path","stone"):
            for n in range(3):
                px=x+rng.uniform(-19,19);py=y+rng.uniform(-7,6)
                a.poly(diamond(px,py,7.8,3.6),tone(base,.14 if n==0 else -.084))
            for idx,other in enumerate((get(i,j-1),get(i+1,j),get(i,j+1),get(i-1,j))):
                if other["kind"]=="grass":
                    a.line([pts[idx],pts[(idx+1)%4]],p["rim"],2.6)
        else:
            for _ in range(8):
                px=x+rng.randint(-25,20);py=y+rng.uniform(-1,1)*(16-abs(px-x)*.45)
                a.line([(px,py),(px+rng.uniform(2,11),py)],mix(p["water"],p["wave"],rng.uniform(.22,1)),1.5)
            if kind=="bridge":
                flip=get(i-1,j)["kind"] not in ("path","bridge","stone")
                sign=-1 if flip else 1
                def coord(u,q):
                    return x+sign*(u+q),y+(u-q)*.50
                for m in range(6):
                    u=-20+m*6.7
                    a.poly([coord(u,-17),coord(u+6.7,-17),coord(u+6.7,17),coord(u,17)],tone(p["rim"],-.12 if m%2 else -.02),tone(p["rim"],-.44),1.3)
                for u in (-18,18):
                    for q in (-17,17):
                        bx,by=coord(u,q)
                        a.block(bx-2,by-10,5,13,p["ink"],1)
                        a.oval(bx,by-9,3,2,p["light"])
    return a.finish()


def location(s,o):
    x,y=project(o["i"],o["j"],s["tiles"][cell(o["i"],o["j"])]["z"])
    return x+o["dx"],y+o["dy"]


def custom(s,kind):
    im=decode_image(s['textures'][kind])
    im.thumbnail((200,225),Image.Resampling.LANCZOS)
    return im,im.width//2,im.height-1


def build(s):
    """Render layer bitmaps once, keep props individually addressable."""
    theme=s["theme"]
    style=style_of(s)
    backgrounds=background(theme,s['seed'],style)
    textures=dict(backgrounds)
    textures["land"]=ground(s)
    shadow=Plane(W,H)
    glows=Image.new("RGBA",(W,H))
    glow=ImageDraw.Draw(glows)
    props=[]
    for ix,o in enumerate(s["objects"]):
        x,y=location(s,o)
        kind=o["kind"];scale=o["scale"]
        v=(ix*13+o["i"]*3+o["j"])%3 if kind in ("pine","bloom","bush") else 0
        im,px,py=custom(s,kind) if kind in s["textures"] else prop(theme,kind,v,style)
        key=kind+"_"+str(v)
        textures[key]=im
        w=max(1,round(im.width*scale));h=max(1,round(im.height*scale))
        if kind!="pool":
            shadow.oval(x+2*scale,y+2*scale,w*.35,h*.045+w*.065,(10,26,47,86))
            shadow.oval(x+7*scale,y+2*scale,w*.47,h*.052+w*.072,(18,42,56,58))
        if kind in ("lamp","house","pagoda","crystal") and theme=="night":
            cx,cy=x+(14 if kind=="lamp" else 0)*scale,y-32*scale
            r=19 if kind=="lamp" else 24
            glow.ellipse((cx-r,cy-r,cx+r,cy+r),fill=(242,171,81,119) if kind!="crystal" else (92,230,244,104))
        props.append(dict(id=o["id"],key=key,layer="props",x=round(x-px*scale),y=round(y-py*scale),w=w,h=h,base=y))
    textures["shade"]=shadow.finish().filter(ImageFilter.GaussianBlur(2))
    ordered=[]
    def fixed(key,l,x,y):
        im=textures[key]
        return dict(id="_"+key,key=key,layer=l,x=x,y=y,w=im.width,h=im.height,base=y)
    for layer in s["layers"]:
        k=layer["id"]
        if k=="props":
            ordered.append(fixed("shade",k,0,0))
            ordered.extend(sorted(props,key=lambda row:row['base']))
            if theme=="night":
                blurred=glows.filter(ImageFilter.GaussianBlur(15))
                textures["lights"]=blurred
                ordered.append(fixed("lights",k,0,0))
        elif k.startswith("plate"):
            texture=layer["texture"]
            im=decode_image(s["textures"][texture])
            textures[texture]=im
            w,h=[max(1,round(z*layer["scale"])) for z in im.size]
            ordered.append(dict(id="_"+k,key=texture,layer=k,x=round(layer["x"]-w/2),y=round(layer["y"]-h/2),
                                w=w,h=h,base=layer["y"]))
        else:
            offset=0 if k=="land" else -MARGIN
            ordered.append(fixed(k,k,offset,offset))
    if style and style[0]=='pixel':
        for key,im in list(textures.items()):
            if key.startswith('user'):continue
            step=3 if im.width>400 else 2
            small=im.resize((max(1,im.width//step),max(1,im.height//step)),Image.Resampling.BOX)
            textures[key]=small.resize(im.size,Image.Resampling.NEAREST)
    return textures,ordered


def compose(s,source=None,pan=(0,0),only=None):
    textures,sprites=source or build(s)
    result=Image.new("RGBA",(W,H))
    layers={o["id"]:o for o in s["layers"]}
    for item in sprites:
        l=layers[item["layer"]]
        if not l["visible"] or (only and item["layer"] not in only):continue
        im=textures[item["key"]]
        if im.size!=(item["w"],item["h"]):im=im.resize((item["w"],item["h"]),Image.Resampling.LANCZOS)
        if l["alpha"]!=1:
            im=im.copy();im.putalpha(im.getchannel('A').point(lambda a:round(a*l["alpha"])))
        x=round(item["x"]-pan[0]*l["depth"]);y=round(item["y"]-pan[1]*l["depth"])
        result.alpha_composite(im,(x,y))
    return result
