"""Bounded store/carry/forward experiment, not a radio driver or BPv7 stack.

Admission happens before JSON/signature work. Sender work does not remove a
receiver's bandwidth, storage or verification cost. Both scopes have budgets.
"""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import math
import struct
import time
import zlib

HEADER=struct.Struct('!3s32sHHIII')
MAX_MESSAGE=8192
MAX_PARTS=128


@dataclass(frozen=True,slots=True)
class FrameProfile:
    magic:bytes
    max_message:int
    max_parts:int
    max_ttl:int
    receiver_rate:int
    receiver_storage:int
    receiver_messages:int


GG1=FrameProfile(b'GG1',8192,128,3600,8192,65536,16)
GG2=FrameProfile(b'GG2',263168,32768,604800,4194304,1048576,4)


def _profile(name):
    # Only these exact, versioned profiles are supported. A peer cannot supply
    # larger limits or make the default legacy receiver accept GG2 packets.
    if type(name) is str and name=='GG1':return GG1
    if type(name) is str and name=='GG2':return GG2
    raise ValueError('OMNI_PROFILE')


def fragment(data,mtu=128,expires=None,now=None,*,profile='GG1'):
    limits=_profile(profile)
    now=time.time() if now is None else now
    if limits is GG2 and (type(now) not in (int,float) or not math.isfinite(now)):raise ValueError('OMNI_EXPIRY')
    expires=int(now+(limits.max_ttl if limits is GG2 else 300)) if expires is None else expires
    if not isinstance(data,bytes) or not 1<=len(data)<=limits.max_message: raise ValueError('OMNI_MESSAGE_SIZE')
    if type(mtu) is not int or not 64<=mtu<=512: raise ValueError('OMNI_MTU')
    if type(expires) is not int or not now<expires<=now+limits.max_ttl or limits is GG2 and not 0<=expires<=2**32-1: raise ValueError('OMNI_EXPIRY')
    width=mtu-HEADER.size; count=(len(data)+width-1)//width
    if count>limits.max_parts: raise ValueError('OMNI_FRAGMENT_LIMIT')
    digest=hashlib.sha256(data).digest()
    return [HEADER.pack(limits.magic,digest,i,count,len(data),expires,zlib.crc32(data[i*width:(i+1)*width]))+data[i*width:(i+1)*width] for i in range(count)]


class Receiver:
    def __init__(self,bytes_per_minute=None,storage_bytes=None,max_messages=None,clock=time.time,*,profile='GG1'):
        self.profile=_profile(profile)
        bytes_per_minute=self.profile.receiver_rate if bytes_per_minute is None else bytes_per_minute
        storage_bytes=self.profile.receiver_storage if storage_bytes is None else storage_bytes
        max_messages=self.profile.receiver_messages if max_messages is None else max_messages
        if self.profile is GG2 and any(type(value) is not int for value in (bytes_per_minute,storage_bytes,max_messages)):raise ValueError('OMNI_BUDGET')
        if not 512<=bytes_per_minute<=(4194304 if self.profile is GG2 else 1048576) or not 8192<=storage_bytes<=1048576 or not 1<=max_messages<=(4 if self.profile is GG2 else 64): raise ValueError('OMNI_BUDGET')
        self.rate=bytes_per_minute; self.storage=storage_bytes; self.max_messages=max_messages; self.clock=clock
        self.tokens=float(self.rate); self.last=clock(); self.peers=OrderedDict(); self.messages={}; self.seen=OrderedDict()
        self._used=0
        self.stats={'received_bytes':0,'accepted_bytes':0,'rejected':0,'duplicates':0,'delivered':0,'expired':0,'signature_checks':0}

    @property
    def used(self):
        # Legacy callers can remove GG1 messages directly. GG2 queues belong
        # to their receiver; cached counters keep large proof reassembly O(n).
        if self.profile is GG2:return self._used
        return sum(sum(len(p) for p in m['parts'].values()) for m in self.messages.values())

    def prune(self):
        now=self.clock()
        for peer in list(self.peers):
            if now-self.peers[peer][1]>120:del self.peers[peer]
        for key in list(self.messages):
            if self.messages[key]['expires']<=now:
                if self.profile is GG2:self._used-=self.messages[key]['size']
                del self.messages[key]; self.stats['expired']+=1
        for key in list(self.seen):
            if self.seen[key]<=now: del self.seen[key]

    def _admit(self,peer,size):
        now=self.clock(); elapsed=max(0,now-self.last); self.last=now
        self.tokens=min(self.rate,self.tokens+elapsed*self.rate/60)
        peer_rate=self.rate/2
        if peer not in self.peers:
            if len(self.peers)>=32: return False
            self.peers[peer]=[float(peer_rate),now]
        allowance,last=self.peers[peer]; allowance=min(peer_rate,allowance+max(0,now-last)*peer_rate/60)
        # Do not spend global tokens for a peer that has already hit its limit.
        if size>allowance or size>self.tokens: return False
        self.peers[peer]=[allowance-size,now]; self.tokens-=size
        return True

    def receive(self,peer,packet):
        self.prune()
        if isinstance(packet,bytes):self.stats['received_bytes']+=len(packet)
        if not isinstance(peer,str) or not 1<=len(peer)<=64 or not isinstance(packet,bytes) or not HEADER.size<len(packet)<=512:
            return self._reject('MALFORMED')
        if not self._admit(peer,len(packet)): return self._reject('BACKPRESSURE')
        magic,digest,index,count,total,expires,crc=HEADER.unpack(packet[:HEADER.size]); payload=packet[HEADER.size:]
        if magic!=self.profile.magic or not 1<=count<=self.profile.max_parts or index>=count or not 1<=total<=self.profile.max_message or count>total or not self.clock()<expires<=self.clock()+self.profile.max_ttl:
            return self._reject('INVALID_HEADER')
        if self.profile is GG2 and (len(payload)>total or total>count*(512-HEADER.size)):return self._reject('INVALID_HEADER')
        if zlib.crc32(payload)!=crc: return self._reject('BAD_CHECKSUM')
        key=digest.hex()
        if key in self.seen: self.stats['duplicates']+=1; return {'state':'DUPLICATE','id':key}
        message=self.messages.get(key)
        if message and (message['count'],message['total'],message['expires'])!=(count,total,expires): return self._reject('CONFLICT')
        if not message:
            if len(self.messages)>=self.max_messages: return self._reject('QUEUE_FULL')
            message={'count':count,'total':total,'expires':expires,'parts':{},'size':0}
        old=message['parts'].get(index)
        if old is not None:
            if old!=payload: return self._reject('CONFLICT')
            self.stats['duplicates']+=1; return {'state':'DUPLICATE','id':key}
        stored=message['size'] if self.profile is GG2 else sum(map(len,message['parts'].values()))
        if self.used+len(payload)>self.storage or stored+len(payload)>total: return self._reject('STORAGE_FULL')
        self.messages[key]=message; message['parts'][index]=payload; message['size']+=len(payload)
        if self.profile is GG2:self._used+=len(payload)
        self.stats['accepted_bytes']+=len(packet)
        if len(message['parts'])<count: return {'state':'PARTIAL','id':key,'received':len(message['parts']),'total':count}
        data=b''.join(message['parts'][i] for i in range(count)); del self.messages[key]
        if self.profile is GG2:self._used-=message['size']
        if len(data)!=total or hashlib.sha256(data).digest()!=digest: return self._reject('BAD_HASH')
        self.seen[key]=expires
        while len(self.seen)>128: self.seen.popitem(last=False)
        self.stats['delivered']+=1
        return {'state':'DELIVERED','id':key,'data':data}

    def _reject(self,state):
        self.stats['rejected']+=1
        return {'state':state}

    def snapshot(self):
        self.prune()
        return dict(self.stats,queued=len(self.messages),storage_used=self.used,storage_limit=self.storage,
                    bytes_per_minute=self.rate,peers=len(self.peers),global_credit=int(self.tokens))
