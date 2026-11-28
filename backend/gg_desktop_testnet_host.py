"""Route Desktop pairing to its existing local-testnet node, without reopening keys.

The helper owns its profiles and native processes. Only the existing host API is
forwarded through its source-bound command lane; other protocol work stays with
the ordinary Desktop TerminalService.
"""
from copy import deepcopy
import time

from backend import gg_local_testnet as testnet

HOST_COMMANDS=frozenset(testnet.HOST_COMMANDS)


class RoutedHostService:
    def __init__(self, ordinary):
        self.ordinary=ordinary

    def __getattr__(self,name):
        return getattr(self.ordinary,name)

    def _view(self):
        ordinary=self.ordinary.dispatch('protocol.status',{})
        if (ordinary.get('protocol_network') or {}).get('active') is True:
            return ordinary,None
        status=testnet.status()
        controls={'prepared':status.get('existing_topology') is True,
            'helper_alive':status.get('helper_alive') is True,'state':status.get('state',''),
            'genesis_hash':status.get('genesis_hash')}
        ordinary=deepcopy(ordinary)
        ordinary['local_testnet_control']=controls
        managed=status.get('managed_host')
        if (status.get('helper_alive') is not True or not isinstance(managed,dict)
                or managed.get('managed_local_testnet') is not True
                or managed.get('index')!=2 or not isinstance(managed.get('source'),dict)
                or not isinstance(managed.get('snapshot'),dict)):
            return ordinary,None
        view=deepcopy(managed['snapshot'])
        view['local_testnet_control']=controls
        network=view.get('protocol_network') or {}
        if (network.get('active') is not True or network.get('node_role')!='VALIDATOR'
                or network.get('managed_local_testnet') is not True
                or view.get('genesis_hash')!=status.get('genesis_hash')):
            return ordinary,None
        return view,deepcopy(managed)

    def dispatch(self,command,args):
        view,managed=self._view()
        if managed is None:
            return view if command=='protocol.status' else self.ordinary.dispatch(command,args)
        if command=='protocol.status':return view
        if command=='protocol.connections':return {'connections':[]}
        if command not in HOST_COMMANDS:
            raise ValueError('GG_LOCAL_TESTNET_HOST_ONLY')
        source=managed['source']
        admitted=testnet.client_host(managed['index'],command,args,source)
        identifier=admitted.get('command_id')
        if type(identifier) is not str or not identifier:
            raise ValueError('GG_LOCAL_TESTNET_HOST_NOT_QUEUED')
        deadline=time.monotonic()+30
        while True:
            _,current=self._view()
            if current is None or current['source']!=source:
                raise ValueError('GG_LOCAL_TESTNET_HOST_SOURCE_CHANGED')
            result=testnet.host_result(identifier,source)
            state=result.get('state')
            if state=='DONE':
                value=result.get('result')
                if not isinstance(value,dict):raise ValueError('GG_LOCAL_TESTNET_HOST_RESULT')
                return value
            if state=='ERROR':
                error=result.get('result') or {}
                code=error.get('error') if isinstance(error,dict) else None
                if type(code) is not str or not code.startswith('GG_') or len(code)>128:
                    code='GG_LOCAL_TESTNET_HOST_OPERATION_FAILED'
                raise ValueError(code)
            if state not in ('PENDING','RUNNING'):
                raise ValueError('GG_LOCAL_TESTNET_HOST_RESULT')
            if time.monotonic()>=deadline:
                # Never requeue an uncertain host operation on observation timeout.
                raise ValueError('GG_LOCAL_TESTNET_HOST_RESULT_PENDING')
            time.sleep(.1)
