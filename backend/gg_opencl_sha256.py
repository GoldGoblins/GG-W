"""Optional OpenCL SHA-256 worker for public, bounded nonce batches.

The owner must recheck results on the CPU before signing or submitting work.
Run driver calls in a deadline-managed worker if they must be interruptible.
"""

import ctypes as C
import math
import struct
import sys
from threading import RLock


MAX_BATCH = 64
_PROFILED_MAX_BATCH = 4096
_MAX_SEARCH_BATCH = (1 << 16) - 1
_TARGET_KERNEL_NS = 4_000_000
MAX_PREFIX_BYTES = 4096
_BATCH = struct.Struct('>HQH')
_READY = b'\x01'
_PROFILE_ARG = '--profile-kernels'
_PROFILE_VERSION = 2
_SEARCH_ARG = '--search-nonces'
_SEARCH_VERSION = 3
_SEARCH_BATCH = struct.Struct('>HQH32s')
_SEARCH_RESULT = struct.Struct('>QH')
_NO_MATCH = _MAX_SEARCH_BATCH
_PROFILE_READY = struct.Struct('>BH')
_PROFILE_SAMPLE = struct.Struct('>Q')
_DEVICE_NAME_MAX = 200
_NO_KERNEL_SAMPLE = (1 << 64) - 1
_BATCH_TIMEOUT_SECONDS = 2
_DEVICE_TYPE_GPU = 1 << 2
_DEVICE_NOT_FOUND = -1
_NO_PLATFORM = -1001
_QUEUE_PROFILING = 1 << 1
_PROFILING_INFO_NOT_AVAILABLE = -7
_COMMAND_START = 0x1282
_COMMAND_END = 0x1283
_MEM_WRITE_ONLY = 1 << 1
_MEM_READ_ONLY = 1 << 2
_MEM_COPY_HOST_PTR = 1 << 5

_KERNEL = r"""
__constant uint K[64] = {
    0x428a2f98U, 0x71374491U, 0xb5c0fbcfU, 0xe9b5dba5U, 0x3956c25bU, 0x59f111f1U, 0x923f82a4U, 0xab1c5ed5U,
    0xd807aa98U, 0x12835b01U, 0x243185beU, 0x550c7dc3U, 0x72be5d74U, 0x80deb1feU, 0x9bdc06a7U, 0xc19bf174U,
    0xe49b69c1U, 0xefbe4786U, 0x0fc19dc6U, 0x240ca1ccU, 0x2de92c6fU, 0x4a7484aaU, 0x5cb0a9dcU, 0x76f988daU,
    0x983e5152U, 0xa831c66dU, 0xb00327c8U, 0xbf597fc7U, 0xc6e00bf3U, 0xd5a79147U, 0x06ca6351U, 0x14292967U,
    0x27b70a85U, 0x2e1b2138U, 0x4d2c6dfcU, 0x53380d13U, 0x650a7354U, 0x766a0abbU, 0x81c2c92eU, 0x92722c85U,
    0xa2bfe8a1U, 0xa81a664bU, 0xc24b8b70U, 0xc76c51a3U, 0xd192e819U, 0xd6990624U, 0xf40e3585U, 0x106aa070U,
    0x19a4c116U, 0x1e376c08U, 0x2748774cU, 0x34b0bcb5U, 0x391c0cb3U, 0x4ed8aa4aU, 0x5b9cca4fU, 0x682e6ff3U,
    0x748f82eeU, 0x78a5636fU, 0x84c87814U, 0x8cc70208U, 0x90befffaU, 0xa4506cebU, 0xbef9a3f7U, 0xc67178f2U
};

uint rotr(uint x, uint n) { return (x >> n) | (x << (32U - n)); }

uint padded_byte(__global const uchar *prefix, uint size, ulong nonce, uint pos, uint padded) {
    uint length = size + 8U;
    if (pos < size) return prefix[pos];
    if (pos < length) return (uchar)(nonce >> ((length - 1U - pos) * 8U));
    if (pos == length) return 0x80U;
    if (pos >= padded - 8U) return (uchar)(((ulong)length * 8UL) >> ((padded - 1U - pos) * 8U));
    return 0U;
}

void sha_init(uint *state) {
    state[0] = 0x6a09e667U; state[1] = 0xbb67ae85U; state[2] = 0x3c6ef372U; state[3] = 0xa54ff53aU;
    state[4] = 0x510e527fU; state[5] = 0x9b05688cU; state[6] = 0x1f83d9abU; state[7] = 0x5be0cd19U;
}

uint sha_padded_size(uint size) { return (size + 8U + 9U + 63U) & ~63U; }

void sha_blocks(__global const uchar *prefix, uint size, ulong nonce, uint first,
                uint end, uint padded, uint *state) {
    for (uint base = first; base < end; base += 64U) {
        uint w[64];
        for (uint i = 0; i < 16U; i++) {
            uint pos = base + i * 4U;
            w[i] = (padded_byte(prefix, size, nonce, pos, padded) << 24U)
                 | (padded_byte(prefix, size, nonce, pos + 1U, padded) << 16U)
                 | (padded_byte(prefix, size, nonce, pos + 2U, padded) << 8U)
                 | padded_byte(prefix, size, nonce, pos + 3U, padded);
        }
        for (uint i = 16U; i < 64U; i++) {
            uint a = w[i - 15U], b = w[i - 2U];
            w[i] = w[i - 16U] + (rotr(a, 7U) ^ rotr(a, 18U) ^ (a >> 3U))
                 + w[i - 7U] + (rotr(b, 17U) ^ rotr(b, 19U) ^ (b >> 10U));
        }
        uint a = state[0], b = state[1], c = state[2], d = state[3];
        uint e = state[4], f = state[5], g = state[6], h = state[7];
        for (uint i = 0; i < 64U; i++) {
            uint t1 = h + (rotr(e, 6U) ^ rotr(e, 11U) ^ rotr(e, 25U)) + ((e & f) ^ (~e & g)) + K[i] + w[i];
            uint t2 = (rotr(a, 2U) ^ rotr(a, 13U) ^ rotr(a, 22U)) + ((a & b) ^ (a & c) ^ (b & c));
            h = g; g = f; f = e; e = d + t1;
            d = c; c = b; b = a; a = t1 + t2;
        }
        state[0] += a; state[1] += b; state[2] += c; state[3] += d;
        state[4] += e; state[5] += f; state[6] += g; state[7] += h;
    }
}

void sha_nonce(__global const uchar *prefix, uint size, ulong nonce, uint *state) {
    uint padded = sha_padded_size(size);
    sha_init(state);
    sha_blocks(prefix, size, nonce, 0U, padded, padded, state);
}

__kernel void hash_nonces(__global const uchar *prefix, uint size, ulong start, __global uchar *out) {
    size_t id = get_global_id(0);
    uint state[8];
    sha_nonce(prefix, size, start + (ulong)id, state);
    for (uint i = 0; i < 8U; i++) {
        for (uint j = 0; j < 4U; j++)
            out[id * 32U + i * 4U + j] = (uchar)(state[i] >> ((3U - j) * 8U));
    }
}

__kernel void match_nonces(__global const uchar *prefix, uint size, ulong start,
                           __global uchar *matches, __global const uchar *target) {
    size_t id = get_global_id(0);
    uint state[8];
    uint prefix_end = size & ~63U;
    uint padded = sha_padded_size(size);
    __local uint prefix_state[8];
    // The header is identical across the group. The nonce and its padding
    // are hashed per item, using the original total message length.
    if (prefix_end) {
        if (get_local_id(0) == 0) {
            sha_init(state);
            sha_blocks(prefix, size, 0UL, 0U, prefix_end, padded, state);
            for (uint i = 0; i < 8U; i++) prefix_state[i] = state[i];
        }
        barrier(CLK_LOCAL_MEM_FENCE);
        for (uint i = 0; i < 8U; i++) state[i] = prefix_state[i];
    } else {
        sha_init(state);
    }
    sha_blocks(prefix, size, start + (ulong)id, prefix_end, padded, padded, state);
    uchar match = 1;
    for (uint i = 0; i < 8U; i++) {
        uint offset = i * 4U;
        uint word = ((uint)target[offset] << 24U) | ((uint)target[offset + 1U] << 16U)
            | ((uint)target[offset + 2U] << 8U) | (uint)target[offset + 3U];
        if (state[i] != word) {
            match = state[i] < word;
            break;
        }
    }
    matches[id] = match;
}
""".encode("ascii")


def _check(code, step):
    if code:
        raise RuntimeError(f"GG_OPENCL_{step}: {code}")


def _loader():
    try:
        if sys.platform == "win32":
            # Use the system loader, never a DLL from the current directory.
            return C.WinDLL("OpenCL.dll", winmode=0x800)
        if sys.platform == "darwin":
            return C.CDLL("/System/Library/Frameworks/OpenCL.framework/OpenCL")
        return C.CDLL("libOpenCL.so.1")
    except OSError as exc:
        raise RuntimeError("GG_OPENCL_LOADER_UNAVAILABLE") from exc


class _OpenCl:
    def __init__(self, *, profile_kernels=False):
        self._library = _loader()
        handle, uint, ulong, size, integer = C.c_void_p, C.c_uint32, C.c_uint64, C.c_size_t, C.c_int32
        handles, sizes, ints = C.POINTER(handle), C.POINTER(size), C.POINTER(integer)
        functions = {
            "clGetPlatformIDs": (integer, uint, handles, C.POINTER(uint)),
            "clGetPlatformInfo": (integer, handle, uint, size, handle, sizes),
            "clGetDeviceIDs": (integer, handle, ulong, uint, handles, C.POINTER(uint)),
            "clGetDeviceInfo": (integer, handle, uint, size, handle, sizes),
            "clCreateContext": (handle, C.POINTER(C.c_ssize_t), uint, handles, handle, handle, ints),
            "clCreateCommandQueue": (handle, handle, handle, ulong, ints),
            "clCreateProgramWithSource": (handle, handle, uint, C.POINTER(C.c_char_p), sizes, ints),
            "clBuildProgram": (integer, handle, uint, handles, C.c_char_p, handle, handle),
            "clCreateKernel": (handle, handle, C.c_char_p, ints),
            "clCreateBuffer": (handle, handle, ulong, size, handle, ints),
            "clSetKernelArg": (integer, handle, uint, size, handle),
            "clEnqueueNDRangeKernel": (integer, handle, handle, uint, sizes, sizes, sizes, uint, handles, handles),
            "clEnqueueReadBuffer": (integer, handle, handle, uint, size, size, handle, uint, handles, handles),
        }
        for kind in ("MemObject", "Kernel", "Program", "CommandQueue", "Context"):
            functions[f"clRelease{kind}"] = (integer, handle)
        if profile_kernels:
            functions["clGetEventProfilingInfo"] = (integer, handle, uint, size, handle, sizes)
            functions["clReleaseEvent"] = (integer, handle)
        try:
            for name, (restype, *argtypes) in functions.items():
                function = getattr(self._library, name)
                function.restype = restype
                function.argtypes = argtypes
                setattr(self, name, function)
        except AttributeError as exc:
            raise RuntimeError("GG_OPENCL_LOADER_INCOMPATIBLE") from exc

    @staticmethod
    def _name(query, handle, field):
        size = C.c_size_t()
        _check(query(handle, field, 0, None, C.byref(size)), "DEVICE_INFO")
        if not 1 <= size.value <= 4096:
            raise RuntimeError("GG_OPENCL_DEVICE_NAME_SIZE")
        value = C.create_string_buffer(size.value)
        _check(query(handle, field, size.value, value, None), "DEVICE_INFO")
        return "".join(ch for ch in value.value.decode("utf-8", "replace") if ch.isprintable()).strip()

    def _usable(self, device):
        for field in (0x1027, 0x1028):  # CL_DEVICE_AVAILABLE, CL_DEVICE_COMPILER_AVAILABLE
            flag = C.c_uint32()
            if self.clGetDeviceInfo(device, field, C.sizeof(flag), C.byref(flag), None) or not flag.value:
                return False
        return True

    def gpu(self):
        count = C.c_uint32()
        code = self.clGetPlatformIDs(0, None, C.byref(count))
        if code == _NO_PLATFORM or not code and count.value == 0:
            raise RuntimeError("GG_OPENCL_GPU_UNAVAILABLE")
        _check(code, "PLATFORMS")
        if count.value > 64:
            raise RuntimeError("GG_OPENCL_PLATFORM_COUNT")
        platforms = (C.c_void_p * count.value)()
        _check(self.clGetPlatformIDs(count.value, platforms, None), "PLATFORMS")
        options = []
        for platform in platforms:
            name = self._name(self.clGetPlatformInfo, platform, 0x0902)
            vendor = self._name(self.clGetPlatformInfo, platform, 0x0903)
            description = f"{name} {vendor}".casefold()
            if any(text in description for text in ("openclon12", "microsoft", "d3d12")):
                continue
            count.value = 0
            code = self.clGetDeviceIDs(platform, _DEVICE_TYPE_GPU, 0, None, C.byref(count))
            if code == _DEVICE_NOT_FOUND or not code and count.value == 0:
                continue
            _check(code, "GPU_DEVICES")
            if count.value > 64:
                raise RuntimeError("GG_OPENCL_GPU_COUNT")
            devices = (C.c_void_p * count.value)()
            _check(self.clGetDeviceIDs(platform, _DEVICE_TYPE_GPU, count.value, devices, None), "GPU_DEVICES")
            priority = 0 if "nvidia" in description else 1 if "amd" in description or "advanced micro" in description else 2
            for device in devices:
                if self._usable(device):
                    label = self._name(self.clGetDeviceInfo, device, 0x102B)
                    options.append((priority, not ("rtx" in label.casefold()), platform, device, label))
        if not options:
            raise RuntimeError("GG_OPENCL_GPU_UNAVAILABLE")
        return min(options, key=lambda option: option[:2])[2:]


def _created(handle, error, step):
    _check(error.value, step)
    if not handle:
        raise RuntimeError(f"GG_OPENCL_{step}_NO_HANDLE")


class GpuSha256:
    """Context-managed GPU digests in nonce order, with no signing access."""

    def __init__(self, *, profile_kernels=False, compact_search=False):
        self.device_name = ""
        self._profile_kernels = profile_kernels
        self._compact_search = compact_search
        self._lock = RLock()
        self._api = self._context = self._queue = self._program = self._kernel = None
        self._search_kernel = None

    def __enter__(self):
        with self._lock:
            if self._api is not None:
                raise RuntimeError("GG_OPENCL_WORKER_ALREADY_OPEN")
            try:
                api = self._api = _OpenCl(profile_kernels=True) if self._profile_kernels else _OpenCl()
                platform, device, label = api.gpu()
                properties = (C.c_ssize_t * 3)(0x1084, platform, 0)  # CL_CONTEXT_PLATFORM
                selected = C.c_void_p(device)
                error = C.c_int32()
                self._context = api.clCreateContext(properties, 1, C.byref(selected), None, None, C.byref(error))
                _created(self._context, error, "CONTEXT")
                self._queue = api.clCreateCommandQueue(self._context, device,
                    _QUEUE_PROFILING if self._profile_kernels else 0, C.byref(error))
                _created(self._queue, error, "QUEUE")
                source, size = C.c_char_p(_KERNEL), C.c_size_t(len(_KERNEL))
                self._program = api.clCreateProgramWithSource(self._context, 1, C.byref(source), C.byref(size), C.byref(error))
                _created(self._program, error, "PROGRAM")
                _check(api.clBuildProgram(self._program, 1, C.byref(selected), None, None, None), "BUILD")
                self._kernel = api.clCreateKernel(self._program, b"hash_nonces", C.byref(error))
                _created(self._kernel, error, "KERNEL")
                if self._compact_search:
                    self._search_kernel = api.clCreateKernel(self._program, b"match_nonces", C.byref(error))
                    _created(self._search_kernel, error, "KERNEL")
                self.device_name = label or "OpenCL GPU"
                return self
            except BaseException:
                self.close()
                raise

    def digests(self, prefix: bytes, start: int, count: int) -> bytes:
        return self._dispatch(prefix, start, count, profile=False)

    def profiled_digests(self, prefix: bytes, start: int, count: int) -> tuple[bytes, int | None]:
        if not self._profile_kernels:
            raise RuntimeError("GG_OPENCL_PROFILING_NOT_ENABLED")
        return self._dispatch(prefix, start, count, profile=True)

    def search(self, prefix, start, count, target):
        if not self._profile_kernels or not self._compact_search or type(target) is not bytes or len(target)!=32:
            raise ValueError('GG_OPENCL_BATCH_INVALID')
        matches, kernel_ns = self._dispatch(prefix, start, count, profile=True, target=target)
        return matches.find(b'\x01'), kernel_ns

    def _dispatch(self, prefix, start, count, *, profile, target=None):
        limit = _MAX_SEARCH_BATCH if target is not None else _PROFILED_MAX_BATCH if profile else MAX_BATCH
        if (type(prefix) is not bytes or len(prefix) > MAX_PREFIX_BYTES or type(start) is not int
                or type(count) is not int or not 1 <= count <= limit or not 0 <= start <= (1 << 64) - count):
            raise ValueError("GG_OPENCL_BATCH_INVALID")
        with self._lock:
            api = self._api
            kernel = self._search_kernel if target is not None else self._kernel
            if api is None or not kernel:
                raise RuntimeError("GG_OPENCL_WORKER_CLOSED")
            source = C.create_string_buffer(prefix or b"\x00", max(1, len(prefix)))
            output = C.create_string_buffer(count if target is not None else count * 32)
            input_mem = output_mem = target_mem = None
            event = C.c_void_p() if profile else None
            error = C.c_int32()
            try:
                input_mem = api.clCreateBuffer(self._context, _MEM_READ_ONLY | _MEM_COPY_HOST_PTR,
                                               C.sizeof(source), source, C.byref(error))
                _created(input_mem, error, "INPUT_BUFFER")
                output_mem = api.clCreateBuffer(self._context, _MEM_WRITE_ONLY, C.sizeof(output), None, C.byref(error))
                _created(output_mem, error, "OUTPUT_BUFFER")
                arguments = (C.c_void_p(input_mem), C.c_uint32(len(prefix)), C.c_uint64(start), C.c_void_p(output_mem))
                if target is not None:
                    target_bytes = C.create_string_buffer(target, len(target))
                    target_mem = api.clCreateBuffer(self._context, _MEM_READ_ONLY | _MEM_COPY_HOST_PTR,
                                                   C.sizeof(target_bytes), target_bytes, C.byref(error))
                    _created(target_mem, error, "TARGET_BUFFER")
                    arguments += (C.c_void_p(target_mem),)
                for index, argument in enumerate(arguments):
                    _check(api.clSetKernelArg(kernel, index, C.sizeof(argument), C.byref(argument)), "KERNEL_ARG")
                global_size = C.c_size_t(count)
                _check(api.clEnqueueNDRangeKernel(self._queue, kernel, 1, None, C.byref(global_size), None,
                    0, None, C.byref(event) if event is not None else None), "HASH")
                _check(api.clEnqueueReadBuffer(self._queue, output_mem, 1, 0, C.sizeof(output), output, 0, None, None), "READ")
                if profile:
                    return output.raw, self._kernel_duration(api, event)
                return output.raw
            finally:
                if event:
                    api.clReleaseEvent(event)
                for mem in (target_mem, output_mem, input_mem):
                    if mem:
                        api.clReleaseMemObject(mem)

    @staticmethod
    def _kernel_duration(api, event):
        if not event:
            return None
        started, finished = C.c_uint64(), C.c_uint64()
        for field, stamp in ((_COMMAND_START, started), (_COMMAND_END, finished)):
            code = api.clGetEventProfilingInfo(event, field, C.sizeof(stamp), C.byref(stamp), None)
            if code == _PROFILING_INFO_NOT_AVAILABLE:
                return None
            _check(code, "EVENT_TIMING")
        duration = finished.value - started.value
        if not 0 <= duration <= _BATCH_TIMEOUT_SECONDS * 1_000_000_000:
            return None
        return duration

    def close(self):
        with self._lock:
            if self._api is None:
                return
            for name, kind in (("_search_kernel", "Kernel"), ("_kernel", "Kernel"), ("_program", "Program"),
                               ("_queue", "CommandQueue"), ("_context", "Context")):
                handle = getattr(self, name)
                if handle:
                    getattr(self._api, f"clRelease{kind}")(handle)
                    setattr(self, name, None)
            self._api = None

    def __exit__(self, *_):
        self.close()


class GpuNonceSearch:
    """Keep blocking driver calls in a child that never receives keys."""

    def __init__(self, *, hybrid=False, percent=lambda:100, cpu_percent=lambda:100, check=lambda:None, deadline=None,
                 contain=None):
        self.hybrid=hybrid
        self.percent=percent
        self.cpu_percent=cpu_percent
        self.check=check
        self.deadline=deadline
        self.process=None
        self._contain=contain
        self._lease=None
        self.worker_cpu_in_node_group=False
        self.executor=None
        self.device_name=None
        self.device_kernel_ns=0
        self.gpu_attempts=0
        self.profiled_batches=0
        self.batch_count=0
        self.active_seconds=0.0
        self._dispatch_ns=0
        self._measurement_lock=RLock()
        self._gpu_batch_limit=MAX_BATCH
        self._last_batch_finished=0.0
        self._last_budget_seconds=0.0
        self._cpu_attempts=0
        self._cpu_thread_ns=0
        self._cpu_time_complete=True
        self._last_cpu_finished=0.0
        self._last_cpu_seconds=0.0

    def __enter__(self):
        from concurrent.futures import ThreadPoolExecutor

        self.check()
        try:
            self.process=self._spawn()
            if self._contain is not None:
                self._lease=self._contain(self.process)
                self.worker_cpu_in_node_group=True
            self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='GG GPU pipe')
            ready=self.executor.submit(self._read_profile_ready)
            device=self._wait(ready,self.check,12)
            with self._measurement_lock:
                self.device_name=device
        except BaseException:
            self.close()
            raise
        return self

    @staticmethod
    def _spawn():
        import os
        from pathlib import Path
        import subprocess
        from backend.platform_process import background_options

        allowed={'SYSTEMROOT','WINDIR','SYSTEMDRIVE','PATH','PATHEXT','TEMP','TMP','USERPROFILE','HOME',
                 'LD_LIBRARY_PATH','OCL_ICD_VENDORS','OPENCL_VENDOR_PATH'}
        environment={name:value for name,value in os.environ.items() if name.upper() in allowed}
        # The standalone worker uses the standard library. Bypass the Windows
        # venv redirector so the owned one-process lease holds the actual worker.
        executable=getattr(sys,'_base_executable',sys.executable) if os.name=='nt' else sys.executable
        return subprocess.Popen([executable,'-I','-B',str(Path(__file__).resolve()),_SEARCH_ARG],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=environment,
            bufsize=0,**background_options())

    def _read_profile_ready(self):
        stream=self.process.stdout
        version,length=_PROFILE_READY.unpack(_read_exact(stream,_PROFILE_READY.size))
        if version!=_SEARCH_VERSION or not 1<=length<=4*_DEVICE_NAME_MAX:
            raise ValueError('GG_OPENCL_WORKER_READY')
        try:
            device=_read_exact(stream,length).decode('utf-8')
        except UnicodeDecodeError as exc:
            raise ValueError('GG_OPENCL_WORKER_READY') from exc
        if len(device)>_DEVICE_NAME_MAX or not device.strip() or not device.isprintable():
            raise ValueError('GG_OPENCL_WORKER_READY')
        return device

    def _wait(self,future,check,seconds,*,started=None):
        import time

        limit=(time.monotonic() if started is None else started)+seconds
        if self.deadline is not None:limit=min(limit,self.deadline)
        while True:
            check()
            remaining=limit-time.monotonic()
            if remaining<=0:raise ValueError('GG_OPENCL_WORKER_TIMEOUT')
            try:result=future.result(timeout=min(.05,remaining))
            except TimeoutError:continue
            check()
            return result

    def _candidate(self,header,start,count,target):
        request=_SEARCH_BATCH.pack(len(header),start,count,target)+header
        if self.process.stdin.write(request)!=len(request):raise ValueError('GG_OPENCL_WORKER_PIPE')
        stream=self.process.stdout
        kernel_ns,offset=_SEARCH_RESULT.unpack(_read_exact(stream,_SEARCH_RESULT.size))
        if kernel_ns==_NO_KERNEL_SAMPLE:kernel_ns=None
        if kernel_ns is not None and kernel_ns>_BATCH_TIMEOUT_SECONDS*1_000_000_000:
            raise ValueError('GG_OPENCL_EVENT_TIMING')
        if offset==_NO_MATCH:return None,kernel_ns
        if offset>=count:raise ValueError('GG_OPENCL_BATCH_INVALID')
        return start+offset,kernel_ns

    def measurement(self):
        """Return complete OpenCL batches, with device and host time kept separate."""
        with self._measurement_lock:
            result={'device':self.device_name,'kernel_ns':self.device_kernel_ns,'attempts':self.gpu_attempts,
                'profiled_batches':self.profiled_batches,'batches':self.batch_count,'dispatch_ns':self._dispatch_ns}
            if self.hybrid:
                result['cpu']={'attempts':self._cpu_attempts,
                    'thread_ns':self._cpu_thread_ns if self._cpu_time_complete else None}
            return result

    @staticmethod
    def _budget_wait(percent,finished,work_seconds,now):
        if type(percent) not in (int,float) or not math.isfinite(percent) or not .01<=percent<=100:
            raise ValueError('GG_OPENCL_BUDGET_INVALID')
        return finished+work_seconds*(100/percent-1)-now

    def _batch_waits(self, now):
        gpu=self._budget_wait(self.percent(),self._last_batch_finished,self._last_budget_seconds,now)
        cpu=(self._budget_wait(self.cpu_percent(),self._last_cpu_finished,self._last_cpu_seconds,now)
             if self.hybrid else None)
        return gpu,cpu

    def available_batch(self,maximum):
        """Search capacity available before another budget wait, and retry delay."""
        import time

        gpu,cpu=self._batch_waits(time.monotonic())
        if self.percent()==100 or self.hybrid and self.cpu_percent()==100:return maximum,0
        cpu_ready=cpu is not None and cpu<=0
        if gpu<=0:return min(maximum,self._gpu_batch_limit+(MAX_BATCH if cpu_ready else 0)),0
        if cpu_ready:return min(maximum,MAX_BATCH),0
        delay=gpu if cpu is None else min(gpu,cpu)
        return 0,max(.001,delay)

    def _search_cpu(self,prefix,start,count,target):
        import time

        started=time.monotonic()
        began=time.thread_time_ns()
        match=None
        for nonce in range(start,start+count):
            digest=prefix.copy()
            digest.update(nonce.to_bytes(8,'big'))
            if digest.digest()<=target:
                match=nonce
                break
        used=time.thread_time_ns()-began
        self._last_cpu_finished=time.monotonic()
        self._last_cpu_seconds=used/1_000_000_000 if used else self._last_cpu_finished-started
        with self._measurement_lock:
            self._cpu_attempts+=count if match is None else match-start+1
            self._cpu_thread_ns+=used
            # Short CPU batches can fall below the Windows accounting tick.
            self._cpu_time_complete=self._cpu_time_complete and used>0
        return match

    def close(self):
        import subprocess
        from backend.gg_process_termination import process_terminal,wait_process_terminal

        process=self.process
        try:
            if process is not None:
                if not process_terminal(process):
                    try:process.kill()
                    except OSError:
                        if not process_terminal(process):raise
                    wait_process_terminal(process,2)
                if self._lease is not None:
                    self._lease.close()
                    self._lease=None
                self.process=None
                for stream in (process.stdin,process.stdout):stream.close()
        except (OSError,subprocess.TimeoutExpired):
            raise ValueError('GG_OPENCL_WORKER_STOP_PENDING') from None
        finally:
            if self.executor is not None:
                self.executor.shutdown(wait=False,cancel_futures=True)
                self.executor=None

    def __exit__(self,*_):
        self.close()

    def __call__(self, header, start, attempts, target, check):
        import hashlib
        import time
        if type(header) is not bytes or len(header)>MAX_PREFIX_BYTES:raise ValueError('GG_OPENCL_BATCH_INVALID')
        stop=start+attempts
        target=target.to_bytes(32,'big')
        cpu_prefix=hashlib.sha256(header) if self.hybrid else None
        def check_search():
            check()
            if self.deadline is not None and time.monotonic()>=self.deadline:
                raise ValueError('GG_OPENCL_WORKER_TIMEOUT')

        while start<stop:
            # Pace this queue across work jobs. Re-read the live cap during
            # cooldown and never use host dispatch time as GPU telemetry.
            while True:
                check_search()
                wait,cpu_wait=self._batch_waits(time.monotonic())
                if wait<=0:break
                if cpu_wait is not None:
                    if cpu_wait<=0:
                        count=min(MAX_BATCH,stop-start)
                        match=self._search_cpu(cpu_prefix,start,count,target)
                        check_search()
                        if match is not None:return match
                        start+=count
                        if start==stop:return None
                        continue
                    wait=min(wait,cpu_wait)
                time.sleep(min(.02,wait))
            remaining=stop-start
            cpu_ready=cpu_wait is not None and cpu_wait<=0
            # Keep one full dispatch available when possible instead of
            # repeatedly halving a small GPU tail in hybrid mode.
            cpu_count=min(MAX_BATCH,max(0,remaining-MAX_BATCH)) if cpu_ready else 0
            gpu_count=min(remaining-cpu_count,self._gpu_batch_limit)
            first_gpu=start+cpu_count
            began=time.monotonic()
            pending=self.executor.submit(self._candidate,header,first_gpu,gpu_count,target)
            cpu_match=self._search_cpu(cpu_prefix,start,cpu_count,target) if cpu_count else None
            gpu_match,kernel_ns=self._wait(pending,check_search,_BATCH_TIMEOUT_SECONDS,started=began)
            self._last_batch_finished=time.monotonic()
            elapsed=self._last_batch_finished-began
            # An unavailable timer retains conservative host-time pacing.
            self._last_budget_seconds=kernel_ns/1_000_000_000 if kernel_ns else elapsed
            if kernel_ns and (gpu_count>=MAX_BATCH or kernel_ns>_TARGET_KERNEL_NS):
                projected=gpu_count*_TARGET_KERNEL_NS//kernel_ns
                self._gpu_batch_limit=max(MAX_BATCH,min(_MAX_SEARCH_BATCH,gpu_count*2,projected))
            with self._measurement_lock:
                self.active_seconds+=elapsed
                self._dispatch_ns+=round(elapsed*1_000_000_000)
                self.batch_count+=1
                self.gpu_attempts+=gpu_count
                if kernel_ns is not None:
                    self.profiled_batches+=1
                    self.device_kernel_ns+=kernel_ns
            if cpu_match is not None:return cpu_match
            if gpu_match is not None:
                if hashlib.sha256(header+gpu_match.to_bytes(8,'big')).digest()>target:
                    raise ValueError('GG_OPENCL_DIGEST_MISMATCH')
                return gpu_match
            start=first_gpu+gpu_count
        return None


def _read_exact(stream,length):
    result=bytearray()
    while len(result)<length:
        raw=stream.read(length-len(result))
        if not raw:raise ValueError('GG_OPENCL_WORKER_PIPE')
        result.extend(raw)
    return bytes(result)


def _serve_gpu(*, profile_kernels=False, compact_search=False):
    source=sys.stdin.buffer;destination=sys.stdout.buffer
    options={'profile_kernels':profile_kernels or compact_search}
    if compact_search:options['compact_search']=True
    layout=_SEARCH_BATCH if compact_search else _BATCH
    with GpuSha256(**options) as gpu:
        if profile_kernels or compact_search:
            label=gpu.device_name[:_DEVICE_NAME_MAX].encode('utf-8')
            version=_SEARCH_VERSION if compact_search else _PROFILE_VERSION
            destination.write(_PROFILE_READY.pack(version,len(label))+label)
        else:
            # Parents loaded before an on-disk update retain the old pipe format.
            destination.write(_READY)
        destination.flush()
        while first:=source.read(1):
            request=first+_read_exact(source,layout.size-1)
            length,start,count,*targets=layout.unpack(request)
            if length>MAX_PREFIX_BYTES:raise ValueError('GG_OPENCL_BATCH_INVALID')
            prefix=_read_exact(source,length)
            if compact_search:
                offset,kernel_ns=gpu.search(prefix,start,count,targets[0])
                destination.write(_SEARCH_RESULT.pack(_NO_KERNEL_SAMPLE if kernel_ns is None else kernel_ns,
                    _NO_MATCH if offset==-1 else offset))
                destination.flush()
                continue
            if profile_kernels:
                digests,kernel_ns=gpu.profiled_digests(prefix,start,count)
                destination.write(_PROFILE_SAMPLE.pack(_NO_KERNEL_SAMPLE if kernel_ns is None else kernel_ns))
            else:
                digests=gpu.digests(prefix,start,count)
            destination.write(digests);destination.flush()


def probe_gpu():
    """Report a usable compute device after a small, isolated parity check."""
    import json
    import subprocess
    import sys
    from pathlib import Path

    source=("import hashlib,json,time\nfrom backend.gg_opencl_sha256 import GpuSha256\n"
            "prefix=b'GG offline GPU self-test'\n"
            "with GpuSha256() as gpu:\n"
            " start=time.perf_counter_ns()\n result=gpu.digests(prefix,0,8)\n elapsed=time.perf_counter_ns()-start\n"
            " assert result==b''.join(hashlib.sha256(prefix+n.to_bytes(8,'big')).digest() for n in range(8))\n"
            " print(json.dumps({'name':gpu.device_name,'checks':8,'elapsed_ns':elapsed}))\n")
    try:
        completed=subprocess.run([sys.executable,'-X','utf8','-B','-c',source],
            cwd=Path(__file__).resolve().parents[1],capture_output=True,timeout=12,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if completed.returncode or len(completed.stdout)>1024:return None
        value=json.loads(completed.stdout)
        if (type(value) is dict and set(value)=={'name','checks','elapsed_ns'} and type(value['name']) is str
                and 0<len(value['name'])<=200 and value['checks']==8 and type(value['elapsed_ns']) is int and value['elapsed_ns']>0):
            return value
    except (OSError,subprocess.TimeoutExpired,ValueError):
        pass
    return None


if __name__=='__main__':
    if sys.argv[1:] not in ([],[_PROFILE_ARG],[_SEARCH_ARG]):raise SystemExit(2)
    _serve_gpu(profile_kernels=sys.argv[1:]==[_PROFILE_ARG],compact_search=sys.argv[1:]==[_SEARCH_ARG])
