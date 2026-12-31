# Copyright (c) 2015-2017 Matthew Reid. Changed since 2026-11-18 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
import datetime

from wwb_scanner.utils import numpyjson as json

class JSONMixin(object):
    @classmethod
    def from_json(cls, data, **kwargs):
        if isinstance(data, str):
            data = json.loads(data)
        kwargs.update(data)
        kwargs['__from_json__'] = True
        obj = cls(**kwargs)
        obj._deserialize(**kwargs)
        return obj
    def to_json(self, **kwargs):
        d = self._serialize()
        return json.dumps(d, **kwargs)
    def _serialize(self):
        raise NotImplementedError('method must be implemented by subclasses')
    def _deserialize(self, **kwargs):
        pass

@json.register
class JSONEncoder(object):
    _dt_fmt = '%Y-%m-%dT%H:%M:%S.%f %z'
    def encode(self, o):
        if isinstance(o, datetime.datetime):
            return {'__datetime.datetime__':o.strftime(self._dt_fmt)}
        return None
    def decode(self, d):
        if '__datetime.datetime__' in d:
            s = d['__datetime.datetime__']
            fmt = self._dt_fmt
            if s.endswith(' '):
                s = s.strip(' ')
                fmt = fmt.split(' ')[0]
            return datetime.datetime.strptime(s, fmt)
        return d
