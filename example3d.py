"""Explicit offline render test. Never used for a device session."""
import base64
import io
import numpy as np
from PIL import Image
from rgbd import Frame


def sample():
    # Ray intersections with a studio wall, floor, table and calibration objects.
    w, h = 256, 192
    fy = fx = 202.
    cx, cy = (w - 1) / 2, (h - 1) / 2
    i, j = np.indices((h, w))
    u, v = (j - cx) / fx, (i - cy) / fy
    z = np.full_like(u, 4.4)
    rgb = np.empty((h, w, 3), dtype=float)
    rgb[:] = [154, 177, 199]
    rgb *= (.97 - .35*u - .23*v)[..., None]
    rgb[(u * z % .67) < .021] *= .86
    rgb[v * z > .91] *= .63
    floor = v*z >= 1.
    z[floor] = 1. / v[floor]
    x = u*z
    tile = ((x // .57 + z // .57) % 2)
    rgb[floor] = np.array([169, 175, 183]) * (.83 + .1*tile[floor, None])
    rgb[floor & (((x % .57) < .014) | ((z % .57) < .014))] *= .67

    def box(a, b, color):
        t0, t1 = np.array(a)[:, None, None], np.array(b)[:, None, None]
        ray = np.stack((u, v, np.ones_like(u)))
        near = np.minimum(t0/ray, t1/ray)
        far = np.maximum(t0/ray, t1/ray).min(axis=0)
        d = near.max(axis=0)
        visible = (d > 0) & (d < far) & (d < z)
        shade = np.array([.68, 1.15, .91])[near.argmax(axis=0)]
        rgb[visible] = np.array(color) * shade[visible, None]
        z[visible] = d[visible]

    def ball(c, r, color):
        a = u*u + v*v + 1
        b = u*c[0] + v*c[1] + c[2]
        det = b*b - a*(np.dot(c, c)-r*r)
        d = (b - np.sqrt(np.maximum(det, 0))) / a
        visible = (det > 0) & (d < z)
        shade = .52 + .66*np.maximum(0, ((c[0]-u*d)*.58 + (c[1]-v*d)*.74 + (c[2]-d)*.34) / r)
        rgb[visible] = np.array(color) * shade[visible, None]
        z[visible] = d[visible]

    # Low wall cabinets and a framed panel.
    box((-1.78, -.02, 3.88), (1.78, .94, 4.4), (80, 105, 133))
    box((-.87, -1.21, 4.28), (.87, -.33, 4.38), (48, 66, 89))
    box((-.81, -1.15, 4.25), (.81, -.39, 4.28), (236, 230, 213))
    for k in range(7):
        height = (.20, .38, .26, .53, .27, .38, .18)[k]
        x0 = -.58 + k*.17
        box((x0, -.76-height/2, 4.23), (x0+.12, -.76+height/2, 4.25), (34, 124, 155))
    # Warm wood desk.
    for x0 in (-.98, .89):
        for z0 in (2.22, 3.04):
            box((x0, .30, z0), (x0+.092, 1., z0+.09), (59, 63, 73))
    box((-1.09, .215, 2.13), (1.09, .32, 3.26), (208, 146, 91))
    box((-.91, -.33, 2.46), (-.42, .215, 2.94), (31, 158, 159))
    box((-.82, -.58, 2.51), (-.55, -.33, 2.78), (228, 232, 222))
    box((.40, -.105, 2.37), (.86, .215, 2.84), (55, 116, 231))
    ball((.625, -.287, 2.61), .18, (247, 212, 85))
    ball((-.035, -.117, 2.58), .332, (250, 105, 51))
    buf = io.BytesIO()
    Image.fromarray(np.clip(rgb, 0, 255).astype('uint8')).save(buf, format='JPEG', quality=96)
    enc = lambda data: base64.b64encode(data).decode('ascii')
    return [w, h, fx, fy, cx, cy, 'sceneDepth', enc(buf.getvalue())], [w, h, enc(z.astype('<f4').tobytes())]


def frame():
    return Frame(*sample())
