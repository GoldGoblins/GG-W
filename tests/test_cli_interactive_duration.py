"""Finite interactive CLI lifetime with synthetic terminal input and services.

No real application, profile, node, approval store or network is opened.
"""
import asyncio
from contextlib import redirect_stderr,redirect_stdout
import io
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from backend import terminal_cli as cli
from tests import test_terminal_cli as fixtures


class InteractiveDurationArgumentTests(unittest.TestCase):
    def test_finite_start_reuses_exact_service_and_passes_only_validated_duration(self):
        for seconds in (1,300,86400):
            service=fixtures.FakeService();apps=[]
            class App:
                def __init__(self,selected):self.service=selected;self.model=SimpleNamespace();apps.append(self)
                async def run_async(self,**options):
                    self.options=options
                    self.service.dispatch('protocol.account_observe',{'profile':'FreshCliPay'})
                    self.service.close()
            with redirect_stdout(io.StringIO()) as output,patch.object(output,'isatty',return_value=True), \
                    patch.object(cli.sys.stdin,'isatty',return_value=True), \
                    patch.object(cli.sys.stderr,'isatty',return_value=True),patch.object(cli,'TerminalApp',App):
                result=cli.main(['--interactive','--duration-seconds',str(seconds),'--command',
                                 'protocol.run path=existing-run.json'],service_factory=lambda:service)
            self.assertEqual(result,0);self.assertEqual(service.closed,1)
            self.assertIs(apps[0].service,service);self.assertEqual(apps[0].options,{'duration_seconds':seconds})
            self.assertEqual(apps[0].model.view,2)
            self.assertEqual(service.calls,[('protocol.run',{'path':'existing-run.json'}),
                                            ('protocol.account_observe',{'profile':'FreshCliPay'})])

    def test_invalid_lifetime_or_unrelated_command_is_rejected_before_service_creation(self):
        cases=[['--interactive','--duration-seconds',value,'--command','protocol.run path=run.json']
               for value in ('0','-1','86401')]
        cases.extend([['--interactive','--duration-seconds','1'],
                      ['--interactive','--duration-seconds','1','--command','protocol.account_sign profile=Pay'],
                      ['--interactive','--duration-seconds','1','--command','status'],
                      ['--interactive','--duration-seconds','1','--command','protocol.run path=run.json','--json'],
                      ['--interactive','--duration-seconds','1','--command','protocol.run path=run.json','--once'],
                      ['--interactive','--duration-seconds','1','--command','protocol.run path=run.json','--foreground']])
        for arguments in cases:
            with self.subTest(arguments=arguments),redirect_stdout(io.StringIO()) as output, \
                    redirect_stderr(io.StringIO()) as error,patch.object(output,'isatty',return_value=True), \
                    patch.object(cli.sys.stdin,'isatty',return_value=True),patch.object(error,'isatty',return_value=True):
                factory=Mock(side_effect=AssertionError('must not open service'))
                self.assertEqual(cli.main(arguments,service_factory=factory),1);factory.assert_not_called()

    def test_any_redirected_terminal_stream_still_blocks_effects_and_secret_capture(self):
        for redirected in ('stdin','stdout','stderr'):
            with self.subTest(redirected=redirected),redirect_stdout(io.StringIO()) as output, \
                    redirect_stderr(io.StringIO()) as error, \
                    patch.object(cli.sys.stdin,'isatty',return_value=redirected!='stdin'), \
                    patch.object(output,'isatty',return_value=redirected!='stdout'), \
                    patch.object(error,'isatty',return_value=redirected!='stderr'):
                factory=Mock(side_effect=AssertionError('must not open service'))
                self.assertEqual(cli.main(['--interactive','--duration-seconds','1','--command',
                                          'protocol.run path=run.json'],service_factory=factory),1)
                factory.assert_not_called()


class InteractiveDurationLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def until(self,predicate):
        async with asyncio.timeout(4):
            while not predicate():await asyncio.sleep(.01)

    def output(self):
        from prompt_toolkit.output.vt100 import Vt100_Output
        from prompt_toolkit.data_structures import Size
        stream=io.StringIO()
        output=Vt100_Output(stream,lambda:Size(rows=24,columns=80),term='xterm-256color',
                           enable_cpr=False,enable_bell=False)
        return stream,output

    async def test_deadline_returns_control_and_closes_only_its_owned_service_once(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        owned=fixtures.FakeService();unrelated=fixtures.FakeService();stream,output=self.output()
        with create_pipe_input() as pipe:
            app=cli.TerminalApp(owned,input=pipe,output=output)
            await asyncio.wait_for(app.run_async(duration_seconds=1),4)
        self.assertEqual(owned.closed,1);self.assertEqual(unrelated.closed,0)
        self.assertEqual(owned.calls,[]);self.assertTrue(app._closing)
        self.assertFalse(any(task.get_name()=='GG-terminal-duration' for task in asyncio.all_tasks()))

    async def test_timeout_signals_owned_io_before_waiting_for_the_inflight_command(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=fixtures.FakeService();started=threading.Event();release=threading.Event()
        dispatch=service.dispatch
        def blocked(command,arguments):
            if command=='protocol.proof':
                started.set()
                if not release.wait(3):raise ValueError('TEST_FIXTURE_WAS_NOT_STOPPED')
            return dispatch(command,arguments)
        service.dispatch=blocked
        def close():service.closed+=1;release.set()
        service.close=close;stream,output=self.output()
        with create_pipe_input() as pipe:
            app=cli.TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async(duration_seconds=1))
            try:
                await self.until(lambda:bool(app.model.state) and not app.model.busy)
                app.submit('protocol.proof',{'kind':'account','selector':'PUBLIC-TEST-ADDRESS'})
                await self.until(started.is_set)
                await asyncio.wait_for(task,4)
            finally:
                release.set()
                if not task.done():app.application.exit();await asyncio.wait_for(task,4)
        self.assertEqual(service.closed,1);self.assertTrue(release.is_set());self.assertFalse(app.model.busy)
        self.assertEqual(len(service.calls),1)

    async def test_timeout_cancels_a_hidden_prompt_before_releasing_the_service(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=fixtures.FakeService();stream,output=self.output();closed_surfaces=[]
        with create_pipe_input() as pipe:
            app=cli.TerminalApp(service,input=pipe,output=output)
            def close():
                closed_surfaces.append(app._interactive_prompt is None and app._private_application is None)
                service.closed+=1
            service.close=close;task=asyncio.create_task(app.run_async(duration_seconds=1))
            try:
                await self.until(lambda:bool(app.model.state) and not app.model.busy)
                app.submit('wallet.create',{'label':'Disposable synthetic prompt'})
                await self.until(lambda:'Fixture password:' in stream.getvalue())
                pipe.send_text('synthetic-private-prefix')
                await asyncio.wait_for(task,4)
            finally:
                if not task.done():app.application.exit();await asyncio.wait_for(task,4)
        self.assertEqual(service.closed,1);self.assertEqual(closed_surfaces,[True])
        self.assertIsNone(app._interactive_prompt);self.assertFalse(app.model.busy)
        self.assertNotIn('synthetic-private-prefix',stream.getvalue())
        self.assertNotIn('synthetic-private-prefix',repr(app.model))

    async def test_user_exit_cancels_and_drains_the_owned_timer(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=fixtures.FakeService();stream,output=self.output()
        with create_pipe_input() as pipe:
            app=cli.TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async(duration_seconds=300))
            await self.until(lambda:bool(app.model.state) and not app.model.busy)
            pipe.send_text('q');await asyncio.wait_for(task,4)
        self.assertEqual(service.closed,1)
        self.assertFalse(any(task.get_name()=='GG-terminal-duration' for task in asyncio.all_tasks()))

    async def test_timeout_also_drains_a_local_form_prompt(self):
        from prompt_toolkit.input.defaults import create_pipe_input
        service=fixtures.FakeService();stream,output=self.output()
        with create_pipe_input() as pipe:
            app=cli.TerminalApp(service,input=pipe,output=output)
            task=asyncio.create_task(app.run_async(duration_seconds=1))
            try:
                await self.until(lambda:bool(app.model.state) and not app.model.busy)
                pipe.send_text('f')
                await self.until(lambda:'Mottagarens offentliga adress:' in stream.getvalue())
                await asyncio.wait_for(task,4)
            finally:
                if not task.done():
                    if app._form_task is not None:app._form_task.cancel()
                    app.application.exit();await asyncio.wait_for(task,4)
        self.assertEqual(service.closed,1);self.assertEqual(service.calls,[])
        self.assertFalse(app._form_active);self.assertTrue(app._form_task.done())


if __name__=='__main__':unittest.main()
