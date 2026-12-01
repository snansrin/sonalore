"""Theoretical response of the five peaking EQ filters at the clip sample rate.

Not a measured source spectrum, or a prediction of the nonlinear dynamics chain.
"""
import cmath
import math
from .clip_effects import EQ_FREQUENCIES,validate_effects,EQ_WIDTH_OCTAVES

RATE=16000
LOW=50
HIGH=7600


def coefficients(frequency,gain):
    omega=2*math.pi*frequency/RATE
    a=10**(gain/40)
    sin=math.sin(omega)
    alpha=sin*math.sinh(math.log(2)/2*EQ_WIDTH_OCTAVES*omega/sin)
    middle=-2*math.cos(omega)
    return (1+alpha*a,middle,1-alpha*a,1+alpha/a,middle,1-alpha/a)


def response_db(eq,frequencies):
    gains=validate_effects({'eq':eq})['eq']
    filters=[coefficients(f,g) for f,g in zip(EQ_FREQUENCIES,gains) if g]
    result=[]
    for frequency in frequencies:
        if not math.isfinite(frequency) or not 0<frequency<RATE/2:
            raise ValueError('Frekans geçersiz.')
        z=cmath.exp(-2j*math.pi*frequency/RATE)
        z2=z*z
        level=0
        for b0,b1,b2,a0,a1,a2 in filters:
            level+=20*math.log10(abs((b0+b1*z+b2*z2)/(a0+a1*z+a2*z2)))
        result.append(level)
    return result


def curve_points(eq,count=160):
    count=max(2,min(320,int(count)))
    frequencies=[LOW*(HIGH/LOW)**(i/(count-1)) for i in range(count)]
    return list(zip(frequencies,response_db(eq,frequencies)))


def draw_eq(canvas,eq):
    width=max(1,canvas.winfo_width())
    height=max(1,canvas.winfo_height())
    canvas.delete('all')
    canvas.configure(bg='#17212b')
    if width<100 or height<40:
        return
    left,right,top,bottom=34,width-10,8,height-19
    def x(frequency):
        return left+(right-left)*math.log(frequency/LOW)/math.log(HIGH/LOW)
    try:
        points=curve_points(eq)
    except (ValueError,TypeError):
        canvas.create_text(width/2,height/2,text='Geçerli −6…+6 dB değerleri girin.',fill='#cbd5e1')
        return
    maximum=max(6,3*math.ceil(max(abs(db) for _,db in points)/3))
    def y(db):
        return top+(bottom-top)*(maximum-db)/(2*maximum)
    for db in (-maximum,0,maximum):
        py=y(db)
        canvas.create_line(left,py,right,py,fill='#637891' if db==0 else '#344359')
        canvas.create_text(left-3,py,text=f'{db:+g}',anchor='e',fill='#cbd5e1',font=('TkDefaultFont',8))
    for frequency in EQ_FREQUENCIES:
        px=x(frequency)
        canvas.create_line(px,top,px,bottom,fill='#344359',dash=(2,3))
        label=f'{frequency//1000}k' if frequency>=1000 else str(frequency)
        canvas.create_text(px,height-8,text=label,fill='#cbd5e1',font=('TkDefaultFont',8))
    coords=[v for f,db in points for v in (x(f),y(db))]
    canvas.create_line(*coords,fill='#85c4f7',width=2)
    for f,db in zip(EQ_FREQUENCIES,response_db(eq,EQ_FREQUENCIES)):
        px,py=x(f),y(db)
        canvas.create_oval(px-3,py-3,px+3,py+3,fill='#f5c56b',outline='')
