import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
fig,ax=plt.subplots(figsize=(15,7.2)); ax.set_xlim(0,15); ax.set_ylim(0,7.2); ax.axis('off')
def box(x,y,w,h,txt,fs=9,lw=1.4,dash=False,bold_first=True):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.02,rounding_size=0.08',fill=False,lw=lw,ec='k',ls='--' if dash else '-'))
    lines=txt.split('\n')
    if bold_first:
        ax.text(x+w/2,y+h-0.22,lines[0],ha='center',va='top',fontsize=fs+0.5,fontweight='bold')
        ax.text(x+w/2,y+h-0.55,'\n'.join(lines[1:]),ha='center',va='top',fontsize=fs-0.5,linespacing=1.35)
    else: ax.text(x+w/2,y+h/2,txt,ha='center',va='center',fontsize=fs)
def arrow(x0,y0,x1,y1,lab=None,dy=0.12):
    ax.annotate('',xy=(x1,y1),xytext=(x0,y0),arrowprops=dict(arrowstyle='-|>',lw=1.2,color='k',shrinkA=0,shrinkB=0))
    if lab: ax.text((x0+x1)/2,(y0+y1)/2+dy,lab,ha='center',va='bottom',fontsize=7.5)
yc=3.4
box(0.2,yc-0.75,1.7,1.5,'BGT24LTR11\nTX pin 11\nZ ≈ 91 + j38 Ω')
arrow(1.9,yc,2.4,yc)
box(2.4,yc-0.95,2.0,1.9,'Chip launch\ntaper + 2 line sections\n(≈68 Ω / 44 Ω)\n+ 50 Ω GCPW\n|Γ| < −19 dB')
arrow(4.4,yc,4.9,yc,'50 Ω')
box(4.9,yc-1.25,2.3,2.5,'Central series ring\n(level 2)\ninput λ/4 match\n4 taps, 90° apart\nequal split:\ntap takes ¼, ⅓, ½, all\nof the power left')
subs=[('TR','0°','0°'),('BR','270°','−90°'),('BL','180°','−180°'),('TL','90°','−270°')]
ys=[6.0,4.3,2.6,0.9]
for (n,r,p),y in zip(subs,ys):
    ax.annotate('',xy=(8.0,y),xytext=(7.2,yc),arrowprops=dict(arrowstyle='-|>',lw=1.1,color='k',connectionstyle='arc3,rad=0'))
    box(8.0,y-0.7,2.7,1.4,'2×2 sub-array %s\nrotated %s, fed at %s\nseries ring, 4 taps 90° apart\n(level 1)'%(n,r,p),fs=8.5)
    for k in range(4):
        yy=y+0.45-0.3*k
        ax.annotate('',xy=(11.35,yy),xytext=(10.7,y),arrowprops=dict(arrowstyle='-|>',lw=0.8,color='k'))
        ax.text(11.4,yy,'patch, rot %d°, fed at %s'%(90*k,'0°' if k==0 else '−%d°'%(90*k)),fontsize=7.2,va='center')
ax.add_patch(plt.Rectangle((11.3,0.1),2.15,6.65,fill=False,lw=1,ls='--'))
ax.text(12.37,6.95,'16 CP patches\n(94 Ω λ/4 each)',ha='center',fontsize=8.5,fontweight='bold')
arrow(13.45,yc,13.95,yc)
box(13.95,yc-0.9,0.95,1.8,'LHCP beam\nAR 0.12 dB\n~14.9 dBic\n(35 µm Cu)',fs=8)
ax.text(0.2,0.55,'Phase of each patch = central-ring phase + sub-array ring phase;\n'
        'its rotation = sub-array rotation + patch rotation (delay = −rotation at both levels).\n'
        'Rx array = mirror image (RHCP). Sequential rotation: Huang [1], Hall [2,3]; series-ring feed: [4,5,7].',
        fontsize=8,va='bottom',color='0.2')
ax.set_title('4×4 CP array feed: two-level sequential rotation with series rings (Tx side shown)',fontsize=11.5,pad=4)
fig.tight_layout(); fig.savefig('results/antenna/story/feed_block_diagram.png',dpi=180,facecolor='white')
