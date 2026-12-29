"""Read contiguous CPU float tensors from trusted R27 torch archives without torch."""
import io, pickle, zipfile, collections
import numpy as np

def read(path):
    with zipfile.ZipFile(path) as z:
        root, = [n[:-8] for n in z.namelist() if n.endswith('/data.pkl')]
        def rebuild(storage, offset, shape, strides, *_):
            _, kind, key, _, size = storage
            if kind != 'float':
                return None
            a = np.frombuffer(z.read(root+'data/'+key), '<f4', count=size, offset=0)
            b = a[offset:offset+int(np.prod(shape))].reshape(shape)
            if b.strides != tuple(s*4 for s in strides):
                raise ValueError('Noncontiguous tensor')
            return b
        class Reader(pickle.Unpickler):
            def find_class(self, mod, name):
                return {('collections','OrderedDict'):collections.OrderedDict,
                        ('torch','FloatStorage'):'float', ('torch','LongStorage'):'long',
                        ('torch._utils','_rebuild_tensor_v2'):rebuild}[mod,name]
            def persistent_load(self, pid):
                return pid
        return Reader(io.BytesIO(z.read(root+'data.pkl'))).load()
