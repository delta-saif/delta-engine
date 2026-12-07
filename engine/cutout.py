import cv2,numpy as np,sys
from scipy import ndimage as ndi
def unframe(img):
    g=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY); h,w=g.shape; dark=(g<100)
    lab,n=ndi.label(dark); sl=ndi.find_objects(lab)
    for i,s in enumerate(sl):
        hh=s[0].stop-s[0].start; ww=s[1].stop-s[1].start
        if hh>0.6*h and ww>0.35*w:
            fill=(lab[s]==i+1).sum()/(hh*ww)
            if fill<0.08:
                m=40; return img[s[0].start+m:s[0].stop-m, s[1].start+m:s[1].stop-m],True
    return img,False
def cut_flood(path,out,sticker=False,border=14):
    img=cv2.imread(path); img,fr=(img,False) if sticker else unframe(img)
    hh0,ww0=img.shape[:2]; bd=int(0.03*min(hh0,ww0))
    g0=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    inner=img[bd:-bd,bd:-bd]; ref=np.median(np.concatenate([inner[0],inner[-1],inner[:,0],inner[:,-1]]),axis=0)
    # paint thin frame remnants in the outer band with the background colour (only dark line pixels)
    band=np.zeros(g0.shape,bool); band[:bd]=band[-bd:]=True; band[:,:bd]=True; band[:,-bd:]=True
    for side in [g0[:bd],g0[-bd:],g0[:,:bd].T,g0[:,-bd:].T]: pass
    linecols=[x for x in list(range(bd))+list(range(ww0-bd,ww0)) if (g0[:,x]<100).mean()>0.3]
    linerows=[y for y in list(range(bd))+list(range(hh0-bd,hh0)) if (g0[y,:]<100).mean()>0.3]
    if (linecols or linerows) and not sticker:
        img=img.copy(); img[band]=ref
    img=cv2.copyMakeBorder(img,20,20,20,20,cv2.BORDER_REPLICATE)
    h,w=img.shape[:2]
    # background colour = median of the edge pixels
    edge=np.concatenate([img[0],img[-1],img[:,0],img[:,-1]]); bg=np.median(edge,axis=0)
    d=np.sqrt(((img.astype(float)-bg)**2).sum(2))
    cand=(d<28).astype(np.uint8)          # bg-like pixels
    lab,n=ndi.label(cand)
    edge_labels=set(np.unique(np.concatenate([lab[0],lab[-1],lab[:,0],lab[:,-1]])))-{0}
    bgmask=np.isin(lab,list(edge_labels))
    obj=~bgmask
    obj=ndi.binary_opening(obj,iterations=1)
    lab2,n2=ndi.label(obj)
    if n2:
        sizes=ndi.sum(obj,lab2,range(1,n2+1)); sl=ndi.find_objects(lab2); keep=[]
        for i,s in enumerate(sizes):
            hh=sl[i][0].stop-sl[i][0].start; ww=sl[i][1].stop-sl[i][1].start
            thin=(min(hh,ww)<14 and max(hh,ww)>0.25*min(h,w))
            if s>max(400,0.004*sizes.max()) and not thin: keep.append(i+1)
        mx=int(np.argmax(sizes)); S=sl[mx]
        def ov(s2): return not (s2[0].stop<S[0].start or s2[0].start>S[0].stop or s2[1].stop<S[1].start or s2[1].start>S[1].stop)
        keep=[k for k in keep if k==mx+1 or (sizes[k-1]>0.05*sizes[mx] and ov(sl[k-1])) or (sizes[k-1]>0.01*sizes[mx] and ov(sl[k-1]) and min(sl[k-1][0].stop-sl[k-1][0].start,sl[k-1][1].stop-sl[k-1][1].start)>25)]
        obj=np.isin(lab2,keep)
    obj=ndi.binary_fill_holes(obj) if sticker else obj
    a=obj.astype(np.uint8)*255
    rgba=cv2.cvtColor(img,cv2.COLOR_BGR2BGRA)
    if sticker:
        k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*border+1,2*border+1))
        outer=cv2.dilate(a,k)
        outer=cv2.GaussianBlur(outer,(3,3),0)
        canvas=np.zeros_like(rgba)
        # soft shadow
        sh=cv2.GaussianBlur(outer,(0,0),6); sh=np.roll(sh,(6,4),(0,1))
        canvas[...,3]=(sh*0.45).astype(np.uint8)
        # grey hairline + white border
        line=cv2.dilate(outer,np.ones((3,3),np.uint8))
        canvas[line>128]=(170,170,170,255)
        canvas[outer>128]=(255,255,255,255)
        ai=cv2.GaussianBlur(a,(3,3),0).astype(float)/255
        for c in range(3): canvas[...,c]=(rgba[...,c]*ai+canvas[...,c]*(1-ai)).astype(np.uint8)
        canvas[...,3]=np.maximum(canvas[...,3],(ai*255).astype(np.uint8))
        rgba=canvas
    else:
        a=cv2.erode(a,np.ones((2,2),np.uint8)); a=cv2.GaussianBlur(a,(3,3),0)
        rgba[...,3]=a
    ys,xs=np.where(rgba[...,3]>10); rgba=rgba[max(0,ys.min()-4):ys.max()+5,max(0,xs.min()-4):xs.max()+5]
    cv2.imwrite(out,rgba); return fr

def cut(path, out, sticker=False, border=14, ep=None, log=print):
    """Figure on a plain background -> transparent PNG. Switch (channel profile or episode config):
    "cutout": {"method": "rembg" | "flood", "model": "u2netp" | "birefnet-general", "specks": true}. flood = the old method, also the fallback."""
    import channel
    o = channel.option(ep, 'cutout', method='flood', model='u2netp', specks=True)
    if o['method'] == 'rembg' and not sticker:
        try:
            from cutout_ai import cut_rembg
            cut_rembg(path, out, o['model'], o['specks']); return 'rembg'
        except Exception as e:
            log(f'cutout: old method used for {path}: {e}')
    cut_flood(path, out, sticker, border); return 'flood'


if __name__=='__main__':
    print(cut(sys.argv[1],sys.argv[2],sys.argv[3]=='s'))
