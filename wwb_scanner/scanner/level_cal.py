"""V23 stage 8c: the place for a level calibration of a receiver.

Nothing in the program uses it: scans, the window and the exports keep the
measured dBFS/Hz. Whether levels are ever converted (to dBm) is a decision of
the owner.
"""
import abc


class LevelCalibration(abc.ABC):
    @abc.abstractmethod
    def to_db(self, psd_dbfs_hz, freq_hz, gain):
        """The levels ``psd_dbfs_hz`` (dBFS/Hz) measured at ``freq_hz`` with
        ``gain`` (in the unit of the receiver profile), calibrated."""


class Identity(LevelCalibration):
    """No calibration: the levels as measured."""

    def to_db(self, psd_dbfs_hz, freq_hz, gain):
        return psd_dbfs_hz
