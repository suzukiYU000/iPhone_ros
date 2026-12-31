"""Optical camera coordinates and an interactive CPU point splat renderer."""
import math
import numpy as np

BACKGROUND = (17, 21, 29)


class Cloud:
    def __init__(self, frame, stamp):
        self.stamp = stamp
        self.width, self.height = frame.w, frame.h
        self.intrinsics = frame.k
        # Use the same XYZ and validity as the PointCloud2 publisher.
        points = np.frombuffer(frame.cloud_bytes(), dtype='<f4').reshape(-1, 4)[:, :3]
        valid = np.isfinite(points).all(axis=1)
        self.xyz = points[valid]
        self.rgb = frame.color.reshape(-1, 3)[valid]
        self.heat = frame.heat.reshape(-1, 3)[valid]
        self.count = len(self.xyz)
        self.center = frame.z[frame.h // 2, frame.w // 2]

    def save(self, path):
        """Export the visible frame in metres, before applying UI transforms."""
        header = ('ply\nformat binary_little_endian 1.0\n'
                  'comment PhoneROS camera optical frame, metres\n'
                  f'comment stamp {self.stamp:.6f}\nelement vertex {self.count}\n'
                  'property float x\nproperty float y\nproperty float z\n'
                  'property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n')
        vertices = np.empty(self.count, dtype=[('position', '<f4', 3), ('rgb', 'u1', 3)])
        vertices['position'] = self.xyz
        vertices['rgb'] = self.rgb
        with open(path, 'wb') as out:
            out.write(header.encode('ascii'))
            out.write(vertices.tobytes())


class Camera:
    def __init__(self):
        self.yaw, self.pitch, self.roll = 0., 0., 0
        self.pan = (0., 0.)
        self.zoom = 1.
        self.pivot = None
        self.distance = 1.

    def fit(self, cloud):
        if not cloud.count:
            return
        # The reset view has the same optical centre as the iPhone. This avoids
        # creating disocclusion gaps in a live frame until the user orbits.
        self.distance = max(.10, float(np.median(cloud.xyz[:, 2])))
        self.pivot = np.array([0., 0., self.distance], dtype=np.float32)
        self.pan = (0., 0.)
        self.zoom = 1.

    def rotate(self, xyz):
        x, y, z = (xyz - self.pivot).T
        for _ in range(self.roll % 4):
            x, y = -y, x
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        x, z = c*x + s*z, -s*x + c*z
        c, s = math.cos(self.pitch), math.sin(self.pitch)
        return x, c*y - s*z, s*y + c*z

    def render(self, cloud, width, height, heat=False):
        if self.pivot is None:
            self.fit(cloud)
        if not cloud.count:
            return np.full((height, width, 3), BACKGROUND, dtype='uint8')
        x, y, z = self.rotate(cloud.xyz)
        z += self.distance
        fx, fy, cx, cy = cloud.intrinsics
        dx, dy = cx - cloud.width/2 + .5, cy - cloud.height/2 + .5
        iw, ih = cloud.width, cloud.height
        for _ in range(self.roll % 4):
            fx, fy, iw, ih, dx, dy = fy, fx, ih, iw, -dy, dx
        scale = min(width / iw, height / ih) * .88 * self.zoom
        safe_z = np.maximum(z, .01)
        px = (x * fx / safe_z + dx) * scale + width * (.5 + self.pan[0])
        py = (y * fy / safe_z + dy) * scale + height * (.5 + self.pan[1])
        keep = np.flatnonzero((z > .01) & (px >= 0) & (px < width) & (py >= 0) & (py < height))
        # The smallest rank wins, independent of input order. Expand each point to
        # a 3x3 square at normal scale, preserving nearest-surface occlusion.
        order = keep[np.argsort(z[keep])]
        count = len(order)
        ids = np.full((height, width), count, dtype=np.int32)
        np.minimum.at(ids, (py[order].astype(int), px[order].astype(int)),
                      np.arange(count, dtype=np.int32))
        radius = min(3, max(1, math.ceil((scale - 1) / 2)))
        for _ in range(radius):
            old = ids.copy()
            np.minimum(ids[1:], old[:-1], out=ids[1:])
            np.minimum(ids[:-1], old[1:], out=ids[:-1])
            old[:] = ids
            np.minimum(ids[:, 1:], old[:, :-1], out=ids[:, 1:])
            np.minimum(ids[:, :-1], old[:, 1:], out=ids[:, :-1])
        palette = np.empty((count + 1, 3), dtype='uint8')
        palette[count] = BACKGROUND
        palette[:count] = (cloud.heat if heat else cloud.rgb)[order]
        return palette[ids]
