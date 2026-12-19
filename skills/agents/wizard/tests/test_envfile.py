import importlib.util
import json
import os
from pathlib import Path
import pty
import select
import signal
import stat
import subprocess
import tempfile
import termios
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('envfile', ROOT / 'envfile.py')
envfile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(envfile)


class DotenvValues(unittest.TestCase):
    UNREADABLE="FIXTURE='it'\\''s invalid'\n"
    WARNING='saving to it will fail: fix it'

    def test_literal_values_round_trip_through_node_and_preserve_following_record(self):
        values=['', ' spaces ', "it's literal", 'a"b', "both '\" quotes", 'slash\\', '$literal', 'first\nsecond', 'first\nsecond\n', 'hash#value', 'with`backtick', 'single\' and ` tick', 'literal\\nsequence']
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'.env'
            for value in values:
                with self.subTest(value=value):
                    path.write_text('SENTINEL=kept\n')
                    envfile.upsert(path,'FIXTURE',value)
                    command=['node','-e','process.loadEnvFile(process.argv[1]); process.stdout.write(JSON.stringify({value:process.env.FIXTURE,sentinel:process.env.SENTINEL}))',str(path)]
                    environment={k:v for k,v in os.environ.items() if k not in ['FIXTURE','SENTINEL']}
                    result=json.loads(subprocess.check_output(command,env=environment,text=True))
                    self.assertEqual(result,{'value':value,'sentinel':'kept'})
                    self.assertEqual([v for k,_,v in envfile.records(path.read_text()) if k=='FIXTURE'],[value])

    def test_multiline_upsert_removes_whole_previous_record_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'.env'
            path.write_text("# keep\nFIXTURE='first\nFAKE_KEY=inside\nlast'\nSENTINEL=kept\nFIXTURE=duplicate\n")
            envfile.upsert(path,'FIXTURE',"it's new")
            first=path.read_bytes()
            envfile.upsert(path,'FIXTURE',"it's new")
            self.assertEqual(path.read_bytes(),first)
            self.assertNotIn('FAKE_KEY',path.read_text())
            self.assertIn('# keep\nSENTINEL=kept\n',path.read_text())

    def test_rejected_value_or_existing_quoting_never_changes_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'.env'
            path.write_text('SENTINEL=kept\n')
            before=path.read_bytes()
            for value in ["all '\"` quotes\nwith#hash",'carriage\rreturn','zero\0byte']:
                with self.assertRaises(ValueError):envfile.upsert(path,'FIXTURE',value)
                self.assertEqual(path.read_bytes(),before)
            path.write_text("FIXTURE='it'\\''s invalid'\nSENTINEL=kept\n")
            before=path.read_bytes()
            with self.assertRaises(ValueError):envfile.upsert(path,'FIXTURE','new')
            self.assertEqual(path.read_bytes(),before)

    def test_creation_permissions_and_existing_symlink_mode_survive(self):
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'real.env';link=Path(directory)/'.env'
            envfile.upsert(target,'FIXTURE','first')
            self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
            target.chmod(0o640);link.symlink_to(target)
            envfile.upsert(link,'FIXTURE','second')
            self.assertTrue(link.is_symlink())
            self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o640)

    def test_bash_library_uses_helper_without_printing_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'.env'
            library=(ROOT/'template.sh').read_text().split('run_wizard() {',1)[0]
            script=Path(directory)/'fixture.sh'
            script.write_text(library+'\nwrite_env FIXTURE "it\'s literal"\n')
            environment={**os.environ,'ENV_FILE':str(path),'WIZARD_ENV_HELPER':str(ROOT/'envfile.py')}
            result=subprocess.run(['bash',str(script)],env=environment,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertNotIn("it's literal",result.stdout+result.stderr)
            self.assertEqual([v for k,_,v in envfile.records(path.read_text()) if k=='FIXTURE'],["it's literal"])

    def ask_script(self,directory,env_text,function):
        path=Path(directory)/'.env'
        path.write_text(env_text)
        library=(ROOT/'template.sh').read_text().split('run_wizard() {',1)[0]
        script=Path(directory)/'fixture.sh'
        script.write_text(library+f'\n{function} FIXTURE "Fixture value"\nprintf "<%s>" "$FIXTURE"\n')
        environment={**os.environ,'ENV_FILE':str(path),'WIZARD_ENV_HELPER':str(ROOT/'envfile.py')}
        return path,['bash',str(script)],environment

    def ask_fixture(self,directory,env_text,function,typed):
        _,command,environment=self.ask_script(directory,env_text,function)
        return subprocess.run(command,input=typed,env=environment,capture_output=True,text=True,timeout=10)

    def test_unreadable_file_warns_before_each_prompt_and_takes_a_typed_value(self):
        for function in ['ask','ask_secret']:
            with self.subTest(function=function), tempfile.TemporaryDirectory() as directory:
                result=self.ask_fixture(directory,self.UNREADABLE,function,'\nnew value\n')
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertEqual(result.stdout.count(self.WARNING),2,result.stdout)
                self.assertTrue(result.stdout.endswith('<new value>'),result.stdout)
                if function=='ask_secret':
                    # Only ask_secret prints its prompt when input isn't a terminal.
                    parts=result.stdout.split('Fixture value')
                    self.assertEqual([self.WARNING in part for part in parts],[True,True,False],result.stdout)

    def test_unreadable_file_fails_at_end_of_input_after_one_warning(self):
        for function in ['ask','ask_secret']:
            with self.subTest(function=function), tempfile.TemporaryDirectory() as directory:
                result=self.ask_fixture(directory,self.UNREADABLE,function,'')
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(result.stdout.count(self.WARNING),1,result.stdout)

    def test_helper_failure_other_than_reading_the_file_does_not_blame_it(self):
        for function in ['ask','ask_secret']:
            with self.subTest(function=function), tempfile.TemporaryDirectory() as directory:
                _,command,environment=self.ask_script(directory,'FIXTURE=saved\n',function)
                environment['WIZARD_ENV_HELPER']=str(Path(directory)/'missing.py')
                result=subprocess.run(command,input='typed\n',env=environment,capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertIn('missing.py',result.stderr)
                self.assertNotIn(self.WARNING,result.stdout)
                self.assertTrue(result.stdout.endswith('<typed>'),result.stdout)

    def read_pty(self,leader,marker):
        seen=b''
        while marker is None or marker not in seen:
            ready,_,_=select.select([leader],[],[],10 if marker else 0.2)
            if not ready:
                self.assertIsNone(marker,seen)
                return seen
            try:
                seen+=os.read(leader,4096)
            except OSError:
                return seen
        return seen

    def test_secret_typed_while_the_file_is_read_again_stays_hidden(self):
        with tempfile.TemporaryDirectory() as directory:
            path,command,environment=self.ask_script(directory,self.UNREADABLE,'ask_secret')
            leader,follower=pty.openpty()
            with subprocess.Popen(command,env=environment,stdin=follower,stdout=follower,stderr=follower,start_new_session=True) as process:
                shown=self.read_pty(leader,b'Fixture value ')
                path.write_text('OTHER=fixed\n')
                os.write(leader,b'\n')
                # The newline after the hidden input: the file is being read again now.
                shown+=self.read_pty(leader,b'\r\n')
                os.write(leader,b'typed-secret\n')
                process.wait(timeout=10)
            shown+=self.read_pty(leader,None)
            self.assertEqual(shown.count(b'typed-secret'),1,shown)
            self.assertTrue(shown.endswith(b'<typed-secret>'),shown)
            self.assertTrue(termios.tcgetattr(follower)[3]&termios.ECHO)
            os.close(leader);os.close(follower)

    def test_ctrl_c_at_a_held_secret_prompt_turns_echo_back_on(self):
        with tempfile.TemporaryDirectory() as directory:
            _,command,environment=self.ask_script(directory,self.UNREADABLE,'ask_secret')
            leader,follower=pty.openpty()
            with subprocess.Popen(command,env=environment,stdin=follower,stdout=follower,stderr=follower,start_new_session=True) as process:
                self.read_pty(leader,b'Fixture value ')
                process.send_signal(signal.SIGINT)
                process.wait(timeout=10)
            self.assertEqual(process.returncode,-signal.SIGINT)
            self.assertTrue(termios.tcgetattr(follower)[3]&termios.ECHO)
            os.close(leader);os.close(follower)

    def test_bare_enter_reads_the_fixed_file_again_and_offers_its_value(self):
        for function in ['ask','ask_secret']:
            with self.subTest(function=function), tempfile.TemporaryDirectory() as directory:
                path,command,environment=self.ask_script(directory,self.UNREADABLE,function)
                with subprocess.Popen(command,env=environment,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0) as process:
                    before=b''
                    while self.WARNING.encode() not in before:
                        ready,_,_=select.select([process.stdout],[],[],10)
                        self.assertTrue(ready,before)
                        chunk=os.read(process.stdout.fileno(),4096)
                        self.assertTrue(chunk,before)
                        before+=chunk
                    path.write_text("FIXTURE='saved'\n")
                    after,errors=process.communicate(b'\n\n',timeout=10)
                output=(before+after).decode()
                self.assertEqual(process.returncode,0,errors)
                self.assertEqual(output.count(self.WARNING),1,output)
                self.assertTrue(output.endswith('<saved>'),output)
                if function=='ask_secret':
                    self.assertEqual(output.count('[Enter keeps current]'),1,output)

    def test_missing_value_accepts_bare_enter_and_saved_value_is_kept(self):
        for function in ['ask','ask_secret']:
            with self.subTest(function=function), tempfile.TemporaryDirectory() as directory:
                result=self.ask_fixture(directory,'OTHER=kept\n',function,'\n')
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertNotIn(self.WARNING,result.stdout)
                self.assertTrue(result.stdout.endswith('<>'),result.stdout)
                result=self.ask_fixture(directory,'FIXTURE="first\\nsecond\\n"\n',function,'\n')
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertTrue(result.stdout.endswith('<first\nsecond\n>'),result.stdout)


if __name__ == '__main__':
    unittest.main()
