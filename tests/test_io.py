# Copyright (c) 2017-2019 Matthew Reid. Changed since 2026-11-02 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only

import numpy as np

def test_importers(data_files):
    from wwb_scanner.file_handlers import BaseImporter

    spec = {}
    for fkey, d in data_files.items():
        if fkey not in spec:
            spec[fkey] = {}
        for skey, fn in d.items():
            spectrum = BaseImporter.import_file(fn)
            spec[fkey][skey] = spectrum

    for fkey, d in spec.items():
        start_freq, end_freq = fkey
        for spectrum in d.values():
            freqs = spectrum.sample_data['frequency']
            assert freqs.min() <= start_freq
            assert freqs.max() >= end_freq
            assert not np.any(np.isnan(spectrum.sample_data['magnitude']))
            assert not np.any(np.isnan(spectrum.sample_data['dbFS']))

def test_exporters(data_files, tmpdir):
    from wwb_scanner.scan_objects import Spectrum

    for fkey, d in data_files.items():
        p = tmpdir.mkdir('-'.join((str(f) for f in fkey)))
        for skey, fn in d.items():
            src_spectrum = Spectrum.import_from_file(fn)
            assert not np.any(np.isnan(src_spectrum.sample_data['magnitude']))
            assert not np.any(np.isnan(src_spectrum.sample_data['dbFS']))
            for ext in ['csv', 'sdb2']:
                exp_fn = p.join('{}_src.{}'.format(skey, ext))
                src_spectrum.export_to_file(filename=str(exp_fn))
                imp_spectrum = Spectrum.import_from_file(str(exp_fn))

                if ext == 'sdb2':
                    # sdb2 gets the scan's own grid when it is regular, else the
                    # 25 kHz grid (the source spectrum itself is not changed;
                    # this test used to pass only because export smoothed it)
                    from wwb_scanner.file_handlers.exporters import wwb_points
                    fk, vals, step = wwb_points(src_spectrum)
                    assert np.allclose(fk / 1000., imp_spectrum.sample_data['frequency'])
                    assert np.array_equal(np.around(vals, 1), np.around(imp_spectrum.sample_data['dbFS'], 1))
                    continue
                # Account for frequency units in KHz for sdb2
                assert np.allclose(src_spectrum.sample_data['frequency'], imp_spectrum.sample_data['frequency'])
                # sdb2 stores dB values rounded to the first decimal
                assert np.array_equal(
                    np.around(src_spectrum.sample_data['dbFS'], 1),
                    np.around(imp_spectrum.sample_data['dbFS'], 1),
                )

def test_io(tmpdir, random_samples):
    from wwb_scanner.scan_objects import Spectrum

    rs = 1.024e6
    nsamp = 256
    step_size = 0.5e6
    freq_range = [572e6, 636e6]

    def build_data(fc):
        freqs, sig, Pxx = random_samples(n=nsamp, rs=rs, fc=fc)

        return freqs, Pxx

    spectrum = Spectrum(step_size=step_size)
    spectrum.color['r'] = 1.

    fc = freq_range[0]

    while True:
        freqs, ff = build_data(fc)
        spectrum.add_sample_set(frequency=freqs, magnitude=np.abs(ff))
        if spectrum.sample_data['frequency'].max() >= freq_range[1] / 1e6:
            break
        fc += step_size

    dB = np.around(spectrum.sample_data['dbFS'], decimals=1)

    p = tmpdir.mkdir('test_io')
    for ext in ['csv', 'sdb2']:
        fn = p.join('foo.{}'.format(ext))
        spectrum.export_to_file(filename=str(fn))
        imp_spectrum = Spectrum.import_from_file(str(fn))

        # V22.9 (audit P3-18): sdb2 points at or below no_data_value (-140)
        # are gaps when read back; the random data here goes below it.
        # V23.1.1: the same for csv (-140 is the gap value of the Shure CSV)
        keep = dB > -140.
        assert np.allclose(spectrum.sample_data['frequency'][keep], imp_spectrum.sample_data['frequency'])
        imp_dB = np.around(imp_spectrum.sample_data['dbFS'], decimals=1)
        assert np.allclose(dB[keep], imp_dB)
