"""Generate the desktop and console icons for PyInstaller."""

from PIL import Image, ImageDraw



def icon(path):
    im = Image.new("RGBA",(512,512))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((2,2,510,510),radius=136,fill="#886af7")
    pts=[(100,360),(166,146),(256,303),(346,146),(412,360)]
    d.line(pts,fill="#ffffff",width=41,joint="curve")
    for x,y in pts:
        d.ellipse((x-20,y-20,x+20,y+20),fill="#ffffff")
    d.ellipse((202,249,310,357),fill="#65ebce",outline="#8768eb",width=15)
    im.save(path,sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
