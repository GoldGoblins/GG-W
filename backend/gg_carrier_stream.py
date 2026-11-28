"""Pure incremental GG2 byte-stream framing, without connection or actor I/O.

Binary is !H length followed by one raw GG2 packet. Text is the existing
GG2:base64 packet line with LF (CRLF is accepted). KISS carries raw GG2 packets
inside KISS host framing only: this is NOT AX.25 addressing, a TNC protocol
integration, or a claim of physical radio compatibility. Integrity/admission
remain the existing carrier receiver's work after packet extraction.
"""
import struct


MAX_FEED_BYTES=64*1024
MIN_PACKET_BYTES=52


def _codec():
    # Selecting/importing a stream format does not load the account/proof
    # codecs. Actual packet operations reuse their existing pure helpers.
    from backend import gg_transaction_carrier
    return gg_transaction_carrier


class StreamFramer:
    """Finite incremental decoder and encoder for one explicitly chosen format.

    maximum_frame is an integer 64..512, kiss_port an integer 0..15. Each feed
    accepts at most 64 KiB and returns all complete raw GG2 packets in order.
    Retained buffers are bounded by the chosen frame size, never chunk size.
    Malformed/truncated input fails the decoder permanently; it never silently
    drops bytes or guesses a different format. finish() closes a clean stream.
    """
    def __init__(self,encoding,*,maximum_frame=512,kiss_port=0):
        if (type(encoding) is not str or encoding not in ('binary','text','kiss')
                or type(maximum_frame) is not int or not 64<=maximum_frame<=512
                or type(kiss_port) is not int or not 0<=kiss_port<=15):
            raise ValueError('GG_CARRIER_STREAM_OPTIONS')
        self._encoding=encoding;self._maximum=maximum_frame;self._port=kiss_port
        self._buffer=bytearray();self._expected=None;self._finished=False;self._failed=False
        self._wire_limit=(maximum_frame+2 if encoding=='binary' else
            4+((maximum_frame+2)//3)*4+1 if encoding=='text' else 2*(maximum_frame+1)+2)

    @property
    def buffered_bytes(self):return len(self._buffer)

    def _open(self):
        if self._failed:raise ValueError('GG_CARRIER_STREAM_FAILED')
        if self._finished:raise ValueError('GG_CARRIER_STREAM_CLOSED')

    def _reject(self,code):
        self._failed=True;self._buffer.clear();self._expected=None
        raise ValueError(code)

    def _packet(self,packet,codec):
        codec._packet(packet)
        if len(packet)>self._maximum:raise ValueError()
        return packet

    def encode(self,packet):
        """Encode one bounded packet; text output always has one terminal LF."""
        self._open();codec=_codec()
        try:
            self._packet(packet,codec)
            if self._encoding=='binary':return struct.pack('!H',len(packet))+packet
            if self._encoding=='text':return codec.frame_to_text(packet).encode('ascii')+b'\n'
            return codec.kiss_encode(packet,port=self._port)
        except ValueError:raise ValueError('GG_CARRIER_STREAM_FRAME') from None

    def _binary(self,value,output,codec):
        self._buffer.append(value)
        if len(self._buffer)==2:
            size=struct.unpack('!H',self._buffer)[0]
            if not MIN_PACKET_BYTES<=size<=self._maximum:raise ValueError()
            self._expected=size+2
        if self._expected is not None and len(self._buffer)==self._expected:
            output.append(self._packet(bytes(self._buffer[2:]),codec))
            self._buffer.clear();self._expected=None

    def _text(self,value,output,codec):
        if value==10:
            line=bytes(self._buffer)
            if line.endswith(b'\r'):line=line[:-1]
            packet=codec.frame_from_text(line.decode('ascii'))
            output.append(self._packet(packet,codec));self._buffer.clear()
            return
        if len(self._buffer)>=self._wire_limit:raise ValueError()
        self._buffer.append(value)

    def _kiss(self,value,output,codec):
        if not self._buffer:
            if value!=0xc0:raise ValueError()
            self._buffer.append(value);return
        if value==0xc0:
            if len(self._buffer)>1:
                packet=codec.kiss_decode(bytes(self._buffer)+b'\xc0',expected_port=self._port)
                output.append(self._packet(packet,codec))
                self._buffer.clear();self._buffer.append(0xc0)
            # FEND is both a boundary and a permitted idle delimiter. This
            # accepts shared boundaries and repeated FENDs between packets.
            return
        if len(self._buffer)>=self._wire_limit-1:raise ValueError()
        self._buffer.append(value)

    def feed(self,data):
        """Extract complete packets; partial reads remain bounded until finish."""
        self._open()
        if type(data) is not bytes:self._reject('GG_CARRIER_STREAM_INPUT')
        if len(data)>MAX_FEED_BYTES:self._reject('GG_CARRIER_STREAM_INPUT_LIMIT')
        codec=_codec();output=[]
        step=self._binary if self._encoding=='binary' else self._text if self._encoding=='text' else self._kiss
        try:
            for value in data:step(value,output,codec)
        except (ValueError,UnicodeError):self._reject('GG_CARRIER_STREAM_FRAME')
        return output

    def finish(self):
        """Reject any unfinished packet/line; a KISS idle FEND is complete."""
        self._open()
        if self._buffer and not (self._encoding=='kiss' and self._buffer==b'\xc0'):
            self._reject('GG_CARRIER_STREAM_TRUNCATED')
        self._buffer.clear();self._finished=True
