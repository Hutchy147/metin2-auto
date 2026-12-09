import cv2, numpy as np, glob, sys
S=sys.argv[1]
fs=sorted(glob.glob(S+"/f/a_*.png"))
for p in fs[::6][:14]:
    im=cv2.imread(p); x0,y0,x1,y1=88,68,296,214
    sub=im[y0:y1,x0:x1]
    hsv=cv2.cvtColor(sub,cv2.COLOR_BGR2HSV)
    m=((hsv[...,2]<125)&(hsv[...,1]>60)).astype(np.uint8)
    m[:25,150:]=0   # contador
    m=cv2.morphologyEx(m,cv2.MORPH_OPEN,np.ones((2,2),np.uint8))
    n,l,st,c=cv2.connectedComponentsWithStats(m)
    comp=sorted([(int(st[i,4]),(int(c[i][0])+x0,int(c[i][1])+y0)) for i in range(1,n) if st[i,4]>=40],reverse=True)
    # circulo: pixeles blancos
    b=((hsv[...,1]<60)&(hsv[...,2]>235)).sum()
    print(p[-9:],comp[:2],"blanco",int(b))
