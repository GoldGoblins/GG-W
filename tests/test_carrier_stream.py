"""Bounded in-memory byte stream fixtures; no actor/device/network/SDK I/O."""
import struct
import unittest

from backend import gg_carrier_stream as stream
from backend import gg_transaction_carrier as codec
from backend import omni_transport as framing


class CarrierStreamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.packets=framing.fragment(b'PUBLIC GG2 stream fixture:'+bytes(range(256)),96,now=1000,profile='GG2')

    def test_options_packet_limits_and_gg1_rejection(self):
        for options in ({'encoding':'unknown'},{'encoding':'BINARY'},{'encoding':None},
                {'encoding':'binary','maximum_frame':63},{'encoding':'binary','maximum_frame':513},
                {'encoding':'text','maximum_frame':True},{'encoding':'kiss','kiss_port':16},
                {'encoding':'kiss','kiss_port':True}):
            with self.subTest(options=options),self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_OPTIONS$'):
                stream.StreamFramer(**options)
        legacy=framing.fragment(b'PUBLIC GG1',now=1000)[0]
        for encoding in ('binary','text','kiss'):
            framer=stream.StreamFramer(encoding)
            with self.subTest(encoding=encoding),self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_FRAME$'):
                framer.encode(legacy)
            with self.assertRaises(ValueError):stream.StreamFramer(encoding,maximum_frame=64).encode(self.packets[0])

    def test_binary_split_headers_payloads_and_many_frames_per_chunk(self):
        encoder=stream.StreamFramer('binary');packet=self.packets[0];wire=encoder.encode(packet)
        self.assertEqual(wire,struct.pack('!H',len(packet))+packet)
        for split in range(len(wire)+1):
            decoder=stream.StreamFramer('binary')
            self.assertEqual(decoder.feed(wire[:split])+decoder.feed(wire[split:]),[packet])
            decoder.finish();self.assertEqual(decoder.buffered_bytes,0)
        packets=self.packets*20;joined=b''.join(encoder.encode(packet) for packet in packets)
        decoder=stream.StreamFramer('binary');self.assertEqual(decoder.feed(joined),packets);decoder.finish()

    def test_text_accepts_segmented_lf_crlf_and_many_lines(self):
        encoded=b''.join(codec.frame_to_text(packet).encode('ascii')+(b'\n' if index%2 else b'\r\n')
            for index,packet in enumerate(self.packets*3))
        for width in (1,3,17,len(encoded)):
            decoder=stream.StreamFramer('text');received=[]
            for offset in range(0,len(encoded),width):received.extend(decoder.feed(encoded[offset:offset+width]))
            self.assertEqual(received,self.packets*3);decoder.finish()
        encoder=stream.StreamFramer('text')
        self.assertEqual(encoder.encode(self.packets[0]),codec.frame_to_text(self.packets[0]).encode('ascii')+b'\n')

    def test_kiss_split_escapes_shared_boundaries_and_idle_delimiters(self):
        encoder=stream.StreamFramer('kiss',kiss_port=12)
        wires=[encoder.encode(packet) for packet in self.packets]
        self.assertTrue(any(b'\xdb\xdc' in wire for wire in wires))
        self.assertTrue(any(b'\xdb\xdd' in wire for wire in wires))
        # Port12's command byte is itself escaped, and each next frame shares
        # the previous final FEND. Empty FENDs are conventional KISS idle.
        joined=b'\xc0\xc0'+wires[0]+b''.join(wire[1:] for wire in wires[1:])+b'\xc0\xc0'
        for width in (1,2,11,len(joined)):
            decoder=stream.StreamFramer('kiss',kiss_port=12);received=[]
            for offset in range(0,len(joined),width):received.extend(decoder.feed(joined[offset:offset+width]))
            self.assertEqual(received,self.packets);decoder.finish()

    def test_invalid_commands_escapes_lengths_and_text_fail_closed(self):
        packet=self.packets[0]
        malformed=(('binary',b'\x00\x00'),('binary',struct.pack('!H',513)),
            ('binary',struct.pack('!H',len(packet))+b'GG1'+packet[3:]),
            ('text',b'GG2:!!!!\n'),('text',b'GG2:\xff\n'),('text',b'\n'),
            ('kiss',b'outside'),('kiss',b'\xc0\x01'+packet+b'\xc0'),
            ('kiss',b'\xc0\x10'+packet+b'\xc0'),('kiss',b'\xc0\x00\xdb\x00\xc0'))
        for encoding,wire in malformed:
            decoder=stream.StreamFramer(encoding)
            with self.subTest(encoding=encoding,length=len(wire)),self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_FRAME$'):
                decoder.feed(wire)
            with self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_FAILED$'):decoder.feed(b'')

    def test_truncation_input_bounds_and_retained_buffer_limits(self):
        for encoding in ('binary','text','kiss'):
            encoder=stream.StreamFramer(encoding);wire=encoder.encode(self.packets[0])
            decoder=stream.StreamFramer(encoding);self.assertEqual(decoder.feed(wire[:-1]),[])
            self.assertLessEqual(decoder.buffered_bytes,1027)
            with self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_TRUNCATED$'):decoder.finish()
            with self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_FAILED$'):decoder.feed(wire[-1:])
            decoder=stream.StreamFramer(encoding)
            with self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_INPUT_LIMIT$'):
                decoder.feed(b'x'*(stream.MAX_FEED_BYTES+1))
            decoder=stream.StreamFramer(encoding)
            with self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_INPUT$'):decoder.feed(bytearray())
            decoder=stream.StreamFramer(encoding);decoder.finish()
            with self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_CLOSED$'):decoder.feed(b'')
        for encoding,wire in (('text',b'x'*690),('kiss',b'\xc0'+b'x'*1027)):
            decoder=stream.StreamFramer(encoding)
            with self.subTest(encoding=encoding),self.assertRaisesRegex(ValueError,'^GG_CARRIER_STREAM_FRAME$'):
                decoder.feed(wire)
            self.assertEqual(decoder.buffered_bytes,0)


if __name__=='__main__':unittest.main()
