import importlib.util
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('target',Path(__file__).resolve().parents[1]/'target.py')
target=importlib.util.module_from_spec(spec)
spec.loader.exec_module(target)

NOW=1_800_000_000
DAY=24*3600
WEEK=7*DAY
# Half the weekly window is still to run, so without slack even pace leaves 50%.
MIDWEEK=NOW+WEEK//2
# The thresholds differ from the script's defaults, so a resolver that ignored them would fail.
CONFIG={'codexUsage':{'skipWhenLeft':10,'paceSlackHours':0},'claude-code':{'review':{'providerInstanceId':'codex','model':'gpt-fixture','effort':{'full':'max','delta':'high'},'serviceTier':'priority'},'computerUse':{'model':'gpt-fixture','effort':{'routine':'medium','hard':'high'},'serviceTier':'priority'}}}


def event(used,resets=NOW+3600,reached=None,secondary=None,stamp='2026-10-24T21:00:00Z',bucket='codex'):
    limits={'limit_id':bucket,'primary':{'used_percent':used,'window_minutes':10080,'resets_at':resets},'secondary':secondary,'rate_limit_reached_type':reached}
    return json.dumps({'timestamp':stamp,'type':'event_msg','payload':{'type':'token_count','rate_limits':limits}},separators=(',',':'))


class TargetResolution(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.home=Path(self.directory.name)
        self.day=self.home/'sessions'/'2026'/'10'/'24'
        self.day.mkdir(parents=True)
        self.config=self.home/'config.json'
        self.config.write_text(json.dumps(CONFIG))
        self.t3_home=''
        self.credits=None
        self.fetches=0
        self.limits=None
        self.reads=0

    def tearDown(self):
        self.directory.cleanup()

    def log(self,name,*lines,mtime=NOW,day=None):
        path=(day or self.day)/name
        path.write_text(''.join(line+'\n' for line in lines))
        os.utime(path,(mtime,mtime))

    def fetch(self):
        self.fetches+=1
        return self.credits

    def read_limits(self,*call):
        self.reads+=1
        return self.limits

    def run_target(self,role,parent='claude-code',now=NOW,mac=True,extra=()):
        stream=StringIO()
        target.read_rate_limits.cache_clear()
        with patch.dict(os.environ,{'HOME':str(self.home),'T3CODE_HOME':self.t3_home,'PSTACK_CONFIG':str(self.config),'CODEX_HOME':str(self.home),'XDG_CACHE_HOME':str(self.home/'cache')}),patch.object(sys,'argv',['target.py','--parent',parent,*extra,role]),patch.object(target.time,'time',return_value=now),patch.object(target,'fetch_reset_credits',self.fetch),patch.object(target,'app_server_call',self.read_limits),patch.object(target,'has_mac_desktop',return_value=mac),redirect_stdout(stream):
            self.assertEqual(target.main(),0)
        return json.loads(stream.getvalue())

    def test_defaults_fill_effort_and_take_the_codex_configured_model(self):
        self.config.write_text('{}')
        (self.home/'config.toml').write_text('model = "gpt-configured"\n\n[profiles.other]\nmodel = "gpt-other"\n')
        self.log('a.jsonl',event(10))
        for role,effort in {'review-full':'xhigh','review-delta':'high','computer-use':'medium','computer-use-hard':'high'}.items():
            result=self.run_target(role)
            self.assertEqual((result['run'],result['model'],result['effort'],result.get('serviceTier')),('codex','gpt-configured',effort,'priority'),role)

    def test_configured_entry_wins_and_gpt_effort_is_capped_at_xhigh(self):
        self.log('a.jsonl',event(10))
        result=self.run_target('review-full')
        self.assertEqual((result['providerInstanceId'],result['model'],result['effort'],result['serviceTier']),('codex','gpt-fixture','xhigh','priority'))
        self.assertEqual(result['usage']['left'],90)

    def test_a_model_table_gives_each_kind_the_model_under_its_effort_key(self):
        self.config.write_text(json.dumps({'claude-code':{'review':{'model':{'full':'gpt-fixture-full','delta':'gpt-fixture-delta'}},'computerUse':{'model':{'routine':'gpt-fixture-routine','hard':'gpt-fixture-hard'}}}}))
        roles=('review-full','review-delta','computer-use','computer-use-hard')
        self.assertEqual([self.run_target(role).get('model') for role in roles],['gpt-fixture-full','gpt-fixture-delta','gpt-fixture-routine','gpt-fixture-hard'])

    def test_a_kind_the_model_table_leaves_out_runs_as_if_no_model_were_set(self):
        (self.home/'config.toml').write_text('model = "gpt-configured"\n')
        self.config.write_text(json.dumps({'claude-code':{'review':{'model':{'full':'gpt-fixture'}},'computerUse':{'model':{'routine':7}}},'codex':{'review':{'model':{'full':'claude-fixture'}}}}))
        roles=('review-full','review-delta','computer-use')
        self.assertEqual([self.run_target(role).get('model') for role in roles],['gpt-fixture','gpt-configured','gpt-configured'])
        self.assertEqual(self.run_target('review-full',parent='codex').get('model'),'claude-fixture')
        self.assertNotIn('model',self.run_target('review-delta',parent='codex'))

    def test_even_pace_steps_down_to_standard_speed_and_the_threshold_to_the_fallback(self):
        for used,resets,run,tier in [(49,MIDWEEK,'codex','priority'),(51,MIDWEEK,'codex','default'),(85,NOW+3600,'codex','priority'),(91,NOW+3600,'fallback',None)]:
            self.log('a.jsonl',event(used,resets=resets))
            result=self.run_target('computer-use')
            self.assertEqual((result['run'],result.get('serviceTier')),(run,tier),used)
        self.assertIn('9% left until',result['reason'])

    def test_review_loop_skips_only_a_confirmed_empty_window(self):
        for role in ('review-full', 'review-delta'):
            for used, reset, expected in [(99.9, MIDWEEK, 'codex'), (100, MIDWEEK, 'fallback'),
                                          (100, NOW, 'codex'), (100, None, 'codex')]:
                self.log('a.jsonl', event(used, resets=reset))
                result = self.run_target(role, extra=('--review-loop',))
                self.assertEqual(result['run'], expected, (role, used, reset))
                self.assertEqual(result['alternate']['effort'], 'high')
            result = self.run_target(role, parent='codex', extra=('--review-loop',))
            self.assertEqual(result['run'], 'claude-code')
            self.assertEqual(result['alternate']['effort'], 'high')
        self.log('a.jsonl', event(100, resets=None, secondary={'used_percent': 100, 'resets_at': MIDWEEK}))
        self.assertEqual(self.run_target('review-full', extra=('--review-loop',))['run'], 'fallback')
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.run_target('computer-use', extra=('--review-loop',))

    def test_pace_slack_allows_a_lead_and_defaults_to_a_day(self):
        # One day into the week, 20% used is behind pace without slack but within a day's lead.
        self.log('a.jsonl',event(20,resets=NOW+6*DAY))
        self.credits=[]
        self.assertEqual(self.run_target('review-full')['serviceTier'],'default')
        self.config.write_text(json.dumps({'codexUsage':{'skipWhenLeft':10}}))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'priority')
        self.log('a.jsonl',event(30,resets=NOW+6*DAY))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'default')

    def test_behind_pace_note_names_the_window_and_the_banked_resets(self):
        self.credits=[]
        self.log('a.jsonl',event(60,resets=MIDWEEK))
        note=self.run_target('review-full')['note']
        self.assertIn('40% left until',note)
        self.assertIn('under the 50% even pace leaves; 0 banked resets',note)

    def test_only_a_banked_reset_that_lapses_before_the_window_resets_keeps_fast_mode(self):
        # 40% left at midweek is 10 points behind pace. A reset that outlasts the window is worth a later week.
        self.log('a.jsonl',event(60,resets=MIDWEEK))
        for credits,tier in [([None],'default'),([MIDWEEK+1],'default'),([MIDWEEK-1],'priority'),([NOW+WEEK//40],'priority'),([NOW-1],'default')]:
            self.credits=credits
            result=self.run_target('review-full')
            (self.home/'cache'/'pstack'/'codex-reset-credits.json').unlink()
            self.assertEqual(result['serviceTier'],tier,credits)
        self.assertEqual(result['usage']['bankedResets'],0)
        self.credits=[MIDWEEK+1]
        self.assertIn('Standard speed: Codex usage 40% left',self.run_target('review-full')['note'])
        (self.home/'cache'/'pstack'/'codex-reset-credits.json').unlink()
        self.credits=[MIDWEEK+1,NOW+WEEK//10,NOW+WEEK//20,NOW+WEEK//8]
        note=self.run_target('review-full')['note']
        self.assertIn('A banked reset expiring 2027-01-15T16:24Z keeps fast mode',note)
        self.assertIn(f'under the 50% even pace leaves; 4 banked resets, 3 expiring before then; the reset guard redeems it before it expires',note)

    def test_floor_keeps_standard_work_for_the_last_days_and_shrinks_as_the_reset_nears(self):
        self.config.write_text(json.dumps({'codexUsage':{'skipWhenLeft':5}}))
        self.credits=[]
        # Two days out, even pace with a day's slack asks for 14%, so the 25% floor decides; half a day out it asks for 7.5%.
        for used,resets,tier in [(70,NOW+2*DAY,'priority'),(80,NOW+2*DAY,'default'),(90,NOW+DAY//2,'priority'),(94,NOW+DAY//2,'default')]:
            self.log('a.jsonl',event(used,resets=resets))
            result=self.run_target('review-full')
            self.assertEqual(result['serviceTier'],tier,used)
        self.assertIn('under the 8% floor; 0 banked resets, 0 expiring before then',result['note'])
        self.config.write_text(json.dumps({'codexUsage':{'skipWhenLeft':5,'floorPercent':20,'reservePerDay':10}}))
        for used,resets in [(80,NOW+2*DAY),(94,NOW+DAY//2)]:
            self.log('a.jsonl',event(used,resets=resets))
            self.assertEqual(self.run_target('review-full')['serviceTier'],'priority',used)

    def test_a_lapsing_reset_runs_fast_mode_below_the_floor_to_the_fallback(self):
        self.config.write_text(json.dumps({'codexUsage':{'skipWhenLeft':5}}))
        self.credits=[NOW+DAY]
        for used,run,tier in [(90,'codex','priority'),(96,'fallback',None)]:
            self.log('a.jsonl',event(used,resets=NOW+2*DAY))
            result=self.run_target('review-full')
            self.assertEqual((result['run'],result.get('serviceTier')),(run,tier),used)
        self.assertIn(f'a banked reset expiring {target.moment(NOW+DAY)} lapses first; the reset guard redeems it before it expires',result['reason'])
        for credits,resets in [([NOW+3*DAY],NOW+2*DAY),([NOW+DAY],'soon')]:
            self.credits=credits
            self.log('a.jsonl',event(96,resets=resets))
            (self.home/'cache'/'pstack'/'codex-reset-credits.json').unlink()
            self.assertNotIn('banked reset',self.run_target('review-full')['reason'],resets)

    def reserve(self,reserve,balance='12345.6789010000',usage=CONFIG['codexUsage'],spend_control=False,**credits):
        self.config.write_text(json.dumps({**CONFIG,'codexUsage':{**usage,'creditReserve':reserve}}))
        self.limits={'rateLimits':{'limitId':'codex','credits':{'hasCredits':True,'unlimited':False,'balance':balance,**credits},'spendControlReached':spend_control}}

    def test_credits_above_the_reserve_keep_codex_running_at_standard_speed(self):
        # A lapsing banked reset would keep fast mode, which costs double the credits.
        self.credits=[NOW+DAY]
        self.log('a.jsonl',event(100,resets=NOW+2*DAY))
        for balance,unlimited in [('12345.6789010000',False),('5000.001',False),('0',True)]:
            self.reserve(5000,balance,unlimited=unlimited)
            for role,extra in [('review-full',()),('computer-use',()),('review-full',('--review-loop',)),('review-delta',('--review-loop',))]:
                result=self.run_target(role,extra=extra)
                self.assertEqual((result['run'],result['model'],result['serviceTier']),('codex','gpt-fixture','default'),(role,extra))
                self.assertEqual(result['note'],'ChatGPT credits above the reserve of 5000 cover this run at standard speed; Codex usage 0% left until 2027-01-17T08:00Z')
            self.assertEqual(self.run_target('interrogate-reviewers')['seats'][2]['alternate']['serviceTier'],'default')

    def test_credits_at_the_reserve_or_unread_fall_back(self):
        self.log('a.jsonl',event(100))
        below,unknown='no spendable ChatGPT credits above the reserve of ','ChatGPT credit balance unknown'
        for reserve,settings,named in [(5000,{'balance':'5000'},below),(5000,{'balance':'4321.5'},below),(5000,{'hasCredits':False},below),(5000,{'spend_control':True},below),(5000,{'balance':'plenty'},unknown),(5000,{'balance':None},unknown),(5000,{'balance':'inf'},unknown),(-1,{'balance':'0'},below)]:
            self.reserve(reserve,**settings)
            for extra in ((),('--review-loop',)):
                result=self.run_target('review-full',extra=extra)
                self.assertEqual(result['run'],'fallback',(settings,extra))
                self.assertIn(f'; {named}',result['reason'])
                self.assertNotIn('4321',result['reason'])
        self.reserve(5000)
        self.limits=None
        self.assertIn('balance unknown',self.run_target('review-full')['reason'])

    def test_the_reserve_bounds_an_empty_window_that_no_other_rule_skips(self):
        for usage,resets,extra in [({'skipWhenLeft':0},NOW+DAY,()),({},None,('--review-loop',))]:
            self.log('a.jsonl',event(100,resets=resets))
            for balance,run,tier in [('5001','codex','default'),('5000','fallback',None)]:
                self.reserve(5000,balance,usage=usage)
                result=self.run_target('review-full',extra=extra)
                self.assertEqual((result['run'],result.get('serviceTier')),(run,tier),(usage,balance))

    def test_a_panel_reads_the_balance_once(self):
        self.reserve(5000)
        self.config.write_text(json.dumps({**json.loads(self.config.read_text()),'claude-code':{'roles':{'arena-runners':['gpt-a','gpt-b','opus']}}}))
        self.log('a.jsonl',event(100))
        self.assertEqual([seat['run'] for seat in self.run_target('arena-runners')['seats']],['codex','codex','claude-code'])
        self.assertEqual(self.reads,1)

    def test_credits_are_read_only_with_a_reserve_and_no_plan_usage_to_spend(self):
        self.reserve(5000)
        self.log('a.jsonl',event(10))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'priority')
        self.reserve(5000,usage={'skipWhenLeft':0})
        self.log('a.jsonl',event(99.9))
        self.assertEqual(self.run_target('review-full')['run'],'codex')
        self.log('a.jsonl',event(100))
        for reserve in (None,'5000'):
            self.reserve(reserve)
            self.assertEqual(self.run_target('review-full')['run'],'fallback')
        self.assertEqual(self.reads,0)

    def test_a_window_shorter_than_a_day_keeps_no_floor(self):
        # With a day's slack, even pace asks nothing of a 5-hour window, so only a floor could slow it.
        self.config.write_text('{}')
        self.log('a.jsonl',event(10,secondary={'used_percent':98,'window_minutes':300,'resets_at':NOW+4*3600}))
        self.assertEqual(self.run_target('bug-fix',parent='codex')['serviceTier'],'priority')

    def test_floor_never_asks_for_more_than_the_whole_window(self):
        self.config.write_text(json.dumps({'codexUsage':{'floorPercent':1000}}))
        self.log('a.jsonl',event(0,resets=NOW+WEEK))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'priority')

    def test_native_codex_roles_have_no_fallback_and_stay_fast_on_a_lapsing_reset(self):
        self.credits=[NOW+DAY]
        self.log('a.jsonl',event(96,resets=NOW+2*DAY))
        self.assertEqual(self.run_target('swarm-workers',parent='codex')['serviceTier'],'priority')

    def test_unknown_banked_resets_leave_a_window_behind_pace_at_standard_speed(self):
        self.log('a.jsonl',event(60,resets=MIDWEEK))
        result=self.run_target('review-full')
        self.assertEqual(result['serviceTier'],'default')
        self.assertIn('banked resets unknown',result['note'])
        self.assertNotIn('bankedResets',result['usage'])

    def test_banked_resets_are_read_only_behind_pace_and_cached_for_an_hour(self):
        self.credits=[None]
        self.log('a.jsonl',event(10,resets=MIDWEEK))
        self.run_target('review-full')
        self.assertEqual(self.fetches,0)
        self.log('a.jsonl',event(60,resets=MIDWEEK))
        self.run_target('review-full')
        self.run_target('swarm-workers',parent='codex',now=NOW+target.RESETS_TTL-1)
        self.assertEqual(self.fetches,1)
        # A failed refresh reads as unknown for its hour instead of renewing the old reading.
        self.credits=None
        result=self.run_target('review-full',now=NOW+target.RESETS_TTL)
        self.assertEqual((self.fetches,result['serviceTier']),(2,'default'))
        self.run_target('review-full',now=NOW+target.RESETS_TTL+1)
        self.assertEqual(self.fetches,2)

    def test_banked_resets_are_cached_per_codex_account(self):
        self.credits=[NOW+DAY]
        self.log('a.jsonl',event(60,resets=MIDWEEK))
        (self.home/'auth.json').write_text(json.dumps({'tokens':{'account_id':'account-a'}}))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'priority')
        self.credits=[]
        (self.home/'auth.json').write_text(json.dumps({'tokens':{'account_id':'account-b'}}))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'default')
        self.assertEqual(self.fetches,2)

    def test_every_window_under_its_line_needs_a_lapsing_reset(self):
        # The reset lapses before the weekly reset but outlasts the 5-hour window, so it covers only the weekly one.
        self.credits=[NOW+WEEK//20]
        self.log('a.jsonl',event(70,resets=MIDWEEK,secondary={'used_percent':70,'window_minutes':300,'resets_at':NOW+9000}))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'default')

    def test_spent_window_falls_back_until_it_resets_whatever_the_reached_flag_says(self):
        self.log('a.jsonl',event(100,reached='rate_limit_reached'))
        self.assertEqual(self.run_target('review-full')['run'],'fallback')
        self.log('a.jsonl',event(100,resets=NOW-1,reached='rate_limit_reached',secondary={'used_percent':20,'window_minutes':300,'resets_at':NOW+60}))
        result=self.run_target('review-full')
        self.assertEqual((result['serviceTier'],result['usage']['left']),('priority',80))

    def test_any_window_under_its_line_decides(self):
        self.log('a.jsonl',event(10,secondary={'used_percent':70,'window_minutes':300,'resets_at':NOW+9000}))
        result=self.run_target('review-full')
        self.assertEqual((result['usage']['left'],result['serviceTier']),(30,'default'))
        self.log('a.jsonl',event(10,secondary={'used_percent':70,'window_minutes':300,'resets_at':NOW+60}))
        self.assertEqual(self.run_target('review-full')['serviceTier'],'priority')

    def test_newest_snapshot_wins_across_logs_even_when_another_log_was_written_later(self):
        self.log('busy.jsonl',event(10,stamp='2026-10-24T20:00:00Z'),'{"type":"response_item","payload":{"output":"long tool result"}}',mtime=NOW)
        self.log('other.jsonl',event(96,stamp='2026-10-24T20:30:00Z'),mtime=NOW-60)
        self.assertEqual(self.run_target('review-full')['run'],'fallback')

    def test_newer_archived_snapshot_disables_fast_mode_even_if_the_active_log_was_written_later(self):
        archive = self.home / 'archived_sessions'
        archive.mkdir()
        self.log('active.jsonl', event(7, resets=MIDWEEK))
        self.log('archived.jsonl', event(53, resets=MIDWEEK, stamp='2026-10-24T21:10:00Z'), day=archive, mtime=NOW-60)
        result = self.run_target('review-full')
        self.assertEqual((result['usage']['left'], result['serviceTier']), (47, 'default'))

    def write_t3_reading(self, used, checked='2026-10-24T22:00:00.000Z', instance='codex', driver='codex', account='account-a', window='primary', home='.t3', **usage):
        """Sign Codex in to account-a and cache T3 Code's reading of the account."""
        caches = self.home / home / 'caches'
        caches.mkdir(parents=True, exist_ok=True)
        resets = datetime.fromtimestamp(MIDWEEK, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
        window = {'id': window, 'kind': 'weekly', 'usedPercent': used, 'windowDurationMins': 10080, 'resetsAt': resets}
        usage = {'checkedAt': checked, 'windows': [window], **usage}
        (caches / f'{instance}.json').write_text(json.dumps({'driver': driver, 'auth': {'workspaceId': account}, 'usageLimits': usage}))
        (self.home / 'auth.json').write_text(json.dumps({'tokens': {'account_id': 'account-a'}}))

    def test_newer_t3_reading_replaces_a_spent_log_after_an_early_reset(self):
        self.log('a.jsonl', event(100, resets=MIDWEEK))
        self.write_t3_reading(0)
        result = self.run_target('review-full')
        self.assertEqual((result['run'], result['usage']), ('codex', {'left': 100, 'seenAt': '2026-10-24T22:00:00.000Z'}))

    def test_t3code_home_moves_the_readings(self):
        self.t3_home = '~/moved'
        self.write_t3_reading(20, home='moved')
        self.assertEqual(self.run_target('review-full')['usage']['left'], 80)

    def test_either_window_of_a_newer_t3_reading_is_paced_like_a_log(self):
        self.log('a.jsonl', event(10, resets=MIDWEEK))
        for window in ('primary', 'secondary'):
            with self.subTest(window):
                self.write_t3_reading(53, window=window)
                result = self.run_target('review-full')
                self.assertEqual((result['usage']['left'], result['serviceTier']), (47, 'default'))

    def test_t3_reading_counts_only_when_later_than_the_log(self):
        self.log('a.jsonl', event(96, stamp='2026-10-24T21:00:00Z'))
        for checked, run in (
            ('2026-10-24T20:00:00.000Z', 'fallback'),
            ('2026-10-24T22:00:00.000+02:00', 'fallback'),
            ('2026-10-24T21:00:00.000Z', 'fallback'),
            ('2026-10-24T21:00:00.001Z', 'codex'),
        ):
            with self.subTest(checked):
                self.write_t3_reading(0, checked=checked)
                self.assertEqual(self.run_target('review-full')['run'], run)

    def test_only_the_signed_in_accounts_t3_reading_counts(self):
        self.log('a.jsonl', event(96))
        self.write_t3_reading(0, instance='codex', account='account-b')
        self.write_t3_reading(0, instance='unnamed', account=None)
        self.assertEqual(self.run_target('review-full')['run'], 'fallback')
        (self.home / 'auth.json').unlink()
        self.assertEqual(self.run_target('review-full')['run'], 'fallback')
        self.write_t3_reading(20, instance='codex-work')
        for role in ('review-full', 'computer-use'):
            self.assertEqual(self.run_target(role)['usage']['left'], 80, role)

    def test_a_spent_window_beside_one_with_room_in_t3s_reading_decides_until_its_reset(self):
        def window(name, used, resets):
            stamp = datetime.fromtimestamp(resets, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
            return {'id': name, 'usedPercent': used, 'windowDurationMins': 10080, 'resetsAt': stamp}

        for spent, roomy in (('primary', 'secondary'), ('secondary', 'primary')):
            with self.subTest(spent):
                windows = [window(spent, 100, NOW + 7200), window(roomy, 30, NOW + 5 * DAY)]
                self.write_t3_reading(0, windows=sorted(windows, key=lambda entry: entry['id']))
                runs = [self.run_target('review-full', now=NOW + seconds)['run'] for seconds in (7199, 7200)]
                self.assertEqual(runs, ['fallback', 'codex'])

    def test_the_newest_of_an_accounts_t3_readings_decides(self):
        for spent, fresh in (('codex', 'codex-work'), ('codex-work', 'codex')):
            with self.subTest(spent):
                self.write_t3_reading(0, instance=fresh)
                self.write_t3_reading(100, instance=spent, checked='2026-10-24T23:00:00.000Z')
                self.assertEqual(self.run_target('review-full')['run'], 'fallback')

    def test_an_unusable_t3_reading_leaves_usage_unknown(self):
        cases = (
            {'unavailable': {'reason': 'timeout'}},
            {'driver': 'claudeAgent'},
            {'checked': None},
            {'checked': 'yesterday'},
            {'windows': None},
            {'windows': [7, {'id': 'primary', 'usedPercent': 'none'}, {'id': 'other', 'usedPercent': 1}]},
        )
        for case in cases:
            with self.subTest(case):
                self.write_t3_reading(100, **case)
                self.assertIn('unknown', self.run_target('review-full')['note'])
        (self.home / '.t3' / 'caches' / 'codex.json').write_text('{not json')
        self.assertIn('unknown', self.run_target('review-full')['note'])

    def test_a_t3_reading_without_the_plans_windows_or_an_unreadable_folder_leaves_the_log_in_charge(self):
        self.log('a.jsonl', event(20))
        self.write_t3_reading(100, window='other')
        self.assertEqual(self.run_target('review-full')['usage']['left'], 80)
        for unreadable in ('x' * 300, '~no-such-user/t3'):
            with self.subTest(unreadable):
                self.t3_home = unreadable
                self.assertEqual(self.run_target('review-full')['usage']['left'], 80)

    def test_inaccessible_archive_entry_preserves_active_usage(self):
        self.log('active.jsonl', event(53, resets=MIDWEEK))
        archive = self.home / 'archived_sessions'
        archive.mkdir()
        blocked = archive / 'blocked.jsonl'
        blocked.touch()
        original_stat = Path.stat

        def stat_except_blocked(path, *args, **kwargs):
            if path == blocked:
                raise PermissionError
            return original_stat(path, *args, **kwargs)

        with patch.object(Path, 'stat', stat_except_blocked):
            result = self.run_target('review-full')
        self.assertEqual(result['serviceTier'], 'default')

    def test_tail_parsing_skips_broken_lines_other_buckets_and_unreadable_entries(self):
        older=self.home/'sessions'/'2026'/'10'/'23'
        older.mkdir()
        self.log('a.jsonl',event(20),'x'*target.TAIL_BYTES,event(80,stamp='2026-10-24T21:10:00Z'),event(1,stamp='2026-10-24T21:20:00Z',bucket='codex_other'),event(5)[:-10],day=older,mtime=NOW-10)
        (self.home/'sessions'/'2026'/'10'/'25').mkdir()
        (self.day/'folder.jsonl').mkdir()
        (self.day/'broken.jsonl').symlink_to(self.home/'missing.jsonl')
        os.mkfifo(self.day/'pipe.jsonl')
        self.assertEqual(self.run_target('review-full')['usage']['left'],20)

    def test_invalid_config_and_log_values_fall_back_to_defaults(self):
        self.config.write_text(json.dumps({'codexUsage':{'skipWhenLeft':'40'},'claude-code':{'review':{'model':7,'effort':{'full':['xhigh']}}}}))
        (self.home/'config.toml').write_text('model = "gpt-configured"\n')
        # Without a reset time, the window has no pace to fall behind.
        self.log('a.jsonl',event(62,resets='soon'))
        result=self.run_target('review-full')
        self.assertEqual((result['run'],result['model'],result['effort'],result['serviceTier'],result['usage']['left']),('codex','gpt-configured','xhigh','priority',38))
        self.config.write_text(json.dumps({'codexUsage':{'skipWhenLeft':10**400}}))
        self.log('a.jsonl',event(62,resets=10**400))
        self.assertEqual(self.run_target('review-full')['usage']['left'],38)
        self.config.write_text('{not json')
        self.assertEqual(self.run_target('review-delta')['effort'],'high')

    def test_unknown_usage_keeps_the_configured_speed(self):
        result=self.run_target('review-full')
        self.assertEqual((result['run'],result['serviceTier']),('codex','priority'))
        self.assertIn('unknown',result['note'])

    def test_codex_parent_reviews_with_claude_without_a_speed_and_runs_computer_use_itself(self):
        self.config.write_text(json.dumps({'codex':{'review':{'model':'claude-fixture','effort':{'full':'max'},'serviceTier':'priority'}}}))
        self.log('a.jsonl',event(99))
        result=self.run_target('review-delta',parent='codex')
        self.assertEqual((result['run'],result['model'],result['effort']),('claude-code','claude-fixture','high'))
        self.assertEqual(self.run_target('review-full',parent='codex')['effort'],'xhigh')
        self.assertNotIn('serviceTier',result)
        self.assertNotIn('usage',result)
        with redirect_stderr(StringIO()),self.assertRaises(SystemExit):
            self.run_target('computer-use',parent='codex')

    def test_computer_use_falls_back_off_a_mac_whatever_the_usage(self):
        self.log('a.jsonl',event(10))
        for role in ('computer-use','computer-use-hard'):
            result=self.run_target(role,mac=False)
            self.assertEqual(result['run'],'fallback',role)
            self.assertIn('Mac desktop',result['reason'])
            self.assertNotIn('usage',result)
        self.assertEqual(self.run_target('review-full',mac=False)['run'],'codex')

    def test_computer_use_on_a_linked_mac_resolves_off_a_mac(self):
        self.log('a.jsonl',event(10))
        result=self.run_target('computer-use',mac=False,extra=('--on-mac',))
        self.assertEqual((result['run'],result['effort']),('codex','medium'))
        self.assertEqual(result['usage']['left'],90)

    def test_claude_native_roles_take_upstream_models_and_efforts_and_codex_keeps_its_own(self):
        self.config.write_text('{}')
        self.log('a.jsonl',event(99))
        self.assertEqual(self.run_target('swarm-workers'),{'role':'swarm-workers','run':'claude-code','model':'opus','effort':'high'})
        for role in ('feature-refactoring','bug-fix','perf-issue','hillclimb','judgment-and-prose'):
            self.assertEqual(self.run_target(role),{'role':role,'run':'claude-code','model':'opus','effort':'xhigh'},role)
        for role in ('coordinator','long-running'):
            self.assertEqual(self.run_target(role),{'role':role,'run':'claude-code'},role)
        self.assertEqual(self.run_target('bug-fix',parent='codex'),{'role':'bug-fix','run':'codex','serviceTier':'priority'})
        self.log('a.jsonl',event(99,resets=MIDWEEK))
        self.assertEqual(self.run_target('swarm-workers',parent='codex'),{'role':'swarm-workers','run':'codex','serviceTier':'default'})

    def test_roles_upstream_retired_are_not_accepted(self):
        for role in ('hardest-tasks','reflect-tooling','reflect-judgment','architect-runners','fast-code'):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                with patch.object(sys,'argv',['target.py','--parent','claude-code',role]):
                    target.main()

    def test_budget_moves_claude_default_efforts_within_the_ladder_capped_at_xhigh(self):
        for budget,workers,code in [('unlimited','high','xhigh'),('large','high','xhigh'),('medium','medium','high'),('small','low','medium'),('huge','high','xhigh')]:
            self.config.write_text(json.dumps({'claude-code':{'budget':budget,'roles':{'bug-fix':{'effort':'low'}}},'codex':{'budget':budget}}))
            self.assertEqual(self.run_target('swarm-workers')['effort'],workers,budget)
            self.assertEqual(self.run_target('judgment-and-prose')['effort'],code,budget)
            self.assertEqual(self.run_target('bug-fix')['effort'],'low',budget)
            self.assertNotIn('effort',self.run_target('bug-fix',parent='codex'),budget)

    def test_configured_native_role_wins_and_inherit_aliases_keep_the_parent_model(self):
        self.config.write_text(json.dumps({'claude-code':{'roles':{'perf-issue':{'model':'haiku','effort':'low'},'swarm-workers':{'model':'inherit-parent'},'hillclimb':{'model':'auto','effort':'max'},'judgment-and-prose':{'model':'sonnet'},'bug-fix':{'model':'fable','effort':'ultra'},'coordinator':{'model':'claude-opus-5-6','effort':'xhigh'},'long-running':{'model':'claude-opus-5-6','effort':'high'}}},'codex':{'roles':{'judgment-and-prose':{'model':'gpt-small','effort':'ultra'}}}}))
        self.assertEqual(self.run_target('perf-issue'),{'role':'perf-issue','run':'claude-code','model':'haiku','effort':'low'})
        self.assertEqual(self.run_target('swarm-workers'),{'role':'swarm-workers','run':'claude-code'})
        self.assertEqual(self.run_target('hillclimb'),{'role':'hillclimb','run':'claude-code','effort':'xhigh'})
        self.assertEqual(self.run_target('judgment-and-prose'),{'role':'judgment-and-prose','run':'claude-code','model':'sonnet','effort':'xhigh'})
        self.assertEqual(self.run_target('bug-fix'),{'role':'bug-fix','run':'claude-code','model':'fable','effort':'xhigh'})
        self.assertEqual(self.run_target('coordinator'),{'role':'coordinator','run':'claude-code','model':'claude-opus-5-6','effort':'xhigh'})
        self.assertEqual(self.run_target('long-running'),{'role':'long-running','run':'claude-code','model':'claude-opus-5-6','effort':'high'})
        self.assertEqual(self.run_target('judgment-and-prose',parent='codex'),{'role':'judgment-and-prose','run':'codex','model':'gpt-small','serviceTier':'priority','effort':'xhigh'})

    def test_codex_native_roles_run_fast_while_usage_allows_and_claude_never_does(self):
        for used,tier in [(49,'priority'),(51,'default')]:
            self.log('a.jsonl',event(used,resets=MIDWEEK))
            self.assertEqual(self.run_target('swarm-workers',parent='codex')['serviceTier'],tier,used)
            self.assertNotIn('serviceTier',self.run_target('swarm-workers'))
        (self.day/'a.jsonl').unlink()
        self.assertEqual(self.run_target('bug-fix',parent='codex')['serviceTier'],'priority')

    def test_unusable_role_values_fall_back_to_the_role_default(self):
        self.config.write_text(json.dumps({'claude-code':{'roles':{'swarm-workers':{'model':None,'effort':'auto'},'feature-refactoring':{'model':7,'effort':'turbo'},'bug-fix':{'effort':'inherit-parent'}}},'codex':{'roles':{'swarm-workers':{'serviceTier':'flex'}}}}))
        self.assertEqual(self.run_target('swarm-workers'),{'role':'swarm-workers','run':'claude-code','model':'opus','effort':'high'})
        self.assertEqual(self.run_target('feature-refactoring'),{'role':'feature-refactoring','run':'claude-code','model':'opus','effort':'xhigh'})
        self.assertEqual(self.run_target('bug-fix'),{'role':'bug-fix','run':'claude-code','model':'opus','effort':'xhigh'})
        self.assertEqual(self.run_target('swarm-workers',parent='codex')['serviceTier'],'priority')


    def test_a_review_target_carries_a_gemini_alternate_at_its_effort_on_both_hosts_and_as_a_fallback(self):
        self.log('a.jsonl',event(10))
        gemini=lambda effort:{'run':'antigravity','model':'gemini-4-neon','effort':effort}
        # The fixture's full effort is max, which no target runs above xhigh.
        self.assertEqual([self.run_target(role)['alternate'] for role in ('review-full','review-delta')],[gemini('xhigh'),gemini('high')])
        self.assertEqual(self.run_target('review-delta',parent='codex')['alternate'],gemini('high'))
        # A mistyped effort reaches neither target.
        self.config.write_text(json.dumps({**CONFIG,'claude-code':{'review':{'effort':{'full':'xhgh'}}}}))
        result=self.run_target('review-full')
        self.assertEqual((result['effort'],result['alternate']),('xhigh',gemini('xhigh')))
        # Each host reads its own review entry.
        self.config.write_text(json.dumps({**CONFIG,'codex':{'review':{'effort':{'delta':'medium'}}}}))
        self.assertEqual(self.run_target('review-delta',parent='codex')['alternate'],gemini('medium'))
        # A configured effort that differs from the role's default reaches the alternate, on a fallback target too.
        self.config.write_text(json.dumps({**CONFIG,'claude-code':{'review':{'effort':{'full':'medium'}}}}))
        self.assertEqual(self.run_target('review-full')['alternate'],gemini('medium'))
        self.log('a.jsonl',event(95))
        result=self.run_target('review-full')
        self.assertEqual((result['run'],result['alternate']),('fallback',gemini('medium')))

    def test_computer_use_and_a_panels_counterpart_seat_carry_no_gemini_alternate(self):
        self.log('a.jsonl',event(95))
        for role in ('computer-use','computer-use-hard'):
            self.assertNotIn('alternate',self.run_target(role),role)
        self.config.write_text(json.dumps({**CONFIG,'claude-code':{**CONFIG['claude-code'],'roles':{'arena-runners':['fable','gpt-seat']}}}))
        self.assertEqual(self.run_target('arena-runners')['seats'][1]['run'],'fallback')
        self.assertNotIn('alternate',self.run_target('arena-runners')['seats'][1])

    def test_claude_code_panel_seats_fable_and_opus_natively_and_gemini_on_antigravity_with_a_codex_alternate(self):
        self.log('a.jsonl',event(10))
        self.assertEqual(self.run_target('arena-runners'),{'role':'arena-runners','seats':[
            {'run':'claude-code','model':'fable','effort':'high'},
            {'run':'claude-code','model':'opus','effort':'high'},
            {'run':'antigravity','model':'gemini-4-neon','effort':'xhigh','alternate':
                {'run':'codex','providerInstanceId':'codex','model':'gpt-fixture','effort':'xhigh','serviceTier':'priority','usage':{'left':90,'seenAt':'2026-10-24T21:00:00Z'}}}]})
        self.config.write_text(json.dumps({**CONFIG,'claude-code':{**CONFIG['claude-code'],'budget':'medium'}}))
        seats=self.run_target('interrogate-reviewers')['seats']
        self.assertEqual([seat['effort'] for seat in seats],['medium','medium','high'])
        self.assertEqual(seats[2]['alternate']['effort'],'high')
        self.log('a.jsonl',event(95))
        seats=self.run_target('arena-runners')['seats']
        self.assertEqual([seat['run'] for seat in seats],['claude-code','claude-code','antigravity'])
        self.assertEqual(seats[2]['alternate']['run'],'fallback')
        self.assertIn('5% left',seats[2]['alternate']['reason'])

    def test_the_gemini_seats_codex_alternate_takes_the_full_review_model(self):
        self.config.write_text(json.dumps({'claude-code':{'review':{'model':{'full':'gpt-fixture-full','delta':'gpt-fixture-delta'}}}}))
        self.assertEqual(self.run_target('arena-runners')['seats'][2]['alternate'].get('model'),'gpt-fixture-full')

    def test_codex_panel_seats_fable_and_opus_on_the_claude_counterpart_and_takes_its_own_model_as_alternate(self):
        self.config.write_text(json.dumps({'codex':{'review':{'providerInstanceId':'claude','model':'claude-fixture','effort':{'full':'xhigh'}},'budget':'small'}}))
        self.log('a.jsonl',event(99,resets=MIDWEEK))
        self.assertEqual(self.run_target('arena-runners',parent='codex'),{'role':'arena-runners','seats':[
            {'run':'claude-code','providerInstanceId':'claude','model':'fable','effort':'low'},
            {'run':'claude-code','providerInstanceId':'claude','model':'opus','effort':'low'},
            {'run':'antigravity','model':'gemini-4-neon','effort':'medium','alternate':{'run':'codex','effort':'medium','serviceTier':'default'}}]})
        self.config.write_text(json.dumps({'codex':{'roles':{'interrogate-reviewers':[{'model':'gemini-4-neon','effort':'max'},'opus']}}}))
        seats=self.run_target('interrogate-reviewers',parent='codex')['seats']
        self.assertEqual((seats[0]['run'],seats[0]['effort'],seats[0]['alternate']['run'],seats[0]['alternate']['effort']),('antigravity','xhigh','codex','xhigh'))
        self.assertEqual(seats[1]['run'],'claude-code')
        self.config.write_text(json.dumps({'codex':{'roles':{'arena-runners':['Gemini-4-Neon','Opus','CLAUDE-x','claudette','geminix','claude-x[1m]']}}}))
        self.assertEqual([seat['run'] for seat in self.run_target('arena-runners',parent='codex')['seats']],['codex']*5+['claude-code'])

    def test_a_configured_panel_list_replaces_the_seats_and_stays_at_or_below_xhigh(self):
        self.log('a.jsonl',event(10))
        self.config.write_text(json.dumps({**CONFIG,'claude-code':{**CONFIG['claude-code'],'roles':{'arena-runners':['opus',{'model':'inherit-parent'},{'model':'gpt-other','effort':'max'},'gemini-4-neon',{'effort':'low'},7]}}}))
        seats=self.run_target('arena-runners')['seats']
        self.assertEqual(seats[:2],[{'run':'claude-code','model':'opus','effort':'high'},{'run':'claude-code'}])
        self.assertEqual((seats[2]['run'],seats[2]['model'],seats[2]['effort']),('codex','gpt-other','xhigh'))
        self.assertEqual((seats[3]['run'],seats[3]['model'],seats[3]['effort']),('antigravity','gemini-4-neon','xhigh'))
        self.assertEqual(len(seats),4)
        self.config.write_text(json.dumps({'claude-code':{'roles':{'arena-runners':[],'interrogate-reviewers':'fable'}}}))
        for role in ('arena-runners','interrogate-reviewers'):
            self.assertEqual([seat.get('model') for seat in self.run_target(role)['seats']],['fable','opus','gemini-4-neon'],role)

FAKE_CODEX='''\
#!/usr/bin/env python3
import json, os, subprocess, sys, time
for line in sys.stdin:
    message = json.loads(line)
    if message.get('id') == 1:
        print(json.dumps({'id': 1, 'result': {}}), flush=True)
    elif message.get('id') == 2:
        if os.environ.get('FAKE_CODEX') == 'hang':
            time.sleep(30)
        if os.environ.get('FAKE_CODEX') == 'orphan':
            # A launcher's child keeps the reply pipe open after the launcher is killed.
            subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
            time.sleep(30)
        print('not json', flush=True)
        print(os.environ['FAKE_CODEX'], flush=True)
'''


class AppServerRead(unittest.TestCase):
    TIMEOUT=2

    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        codex=Path(self.directory.name)/'codex'
        codex.write_text(FAKE_CODEX)
        codex.chmod(codex.stat().st_mode|stat.S_IEXEC)

    def tearDown(self):
        self.directory.cleanup()

    def read(self,reply):
        target.read_rate_limits.cache_clear()
        payload=reply if isinstance(reply,str) else json.dumps({'id':2,'result':{'rateLimitResetCredits':reply}})
        with patch.dict(os.environ,{'PATH':f"{self.directory.name}:{os.environ['PATH']}",'FAKE_CODEX':payload}),patch.object(target,'RESETS_TIMEOUT',self.TIMEOUT):
            return target.fetch_reset_credits()

    def test_available_codex_resets_return_their_expiry_times(self):
        credits=[{'id':'a','resetType':'codexRateLimits','status':'available','expiresAt':NOW},{'status':'redeemed','expiresAt':'never'},
                 {'id':'b','resetType':'codexRateLimits','status':'available','expiresAt':None},{'id':'c','resetType':'otherLimits','status':'available','expiresAt':NOW+1}]
        self.assertEqual(self.read({'availableCount':3,'credits':credits}),[NOW,None])

    def test_expiry_the_reply_does_not_state_reads_as_unknown(self):
        self.assertIsNone(self.read({'availableCount':2,'credits':None}))
        self.assertIsNone(self.read(None))
        self.assertIsNone(self.read({'availableCount':1,'credits':[{'status':'available','expiresAt':'2026-11-06T00:00:00Z'}]}))
        self.assertIsNone(self.read({'availableCount':1,'credits':[{'status':'available'}]}))
        self.assertEqual(self.read({'availableCount':0,'credits':None}),[])

    def test_errors_hangs_and_a_missing_cli_read_as_unknown(self):
        self.assertIsNone(self.read(json.dumps({'id':2,'error':{'message':'not signed in'}})))
        self.assertIsNone(self.read('hang'))
        started=time.monotonic()
        self.assertIsNone(self.read('orphan'))
        # Killing only the launcher leaves its child holding the pipe, so the read overruns the timeout.
        self.assertLess(time.monotonic()-started,self.TIMEOUT+0.5)
        target.read_rate_limits.cache_clear()
        with patch.dict(os.environ,{'PATH':self.directory.name+'/missing'}):
            self.assertIsNone(target.fetch_reset_credits())
        with patch.object(target.os,'name','nt'):
            self.assertIsNone(self.read({'availableCount':0,'credits':None}))


class BankedCredits(unittest.TestCase):
    ROW={'id':'a','resetType':'codexRateLimits','status':'available','expiresAt':NOW}

    def test_available_rows_become_credits(self):
        rows=[self.ROW,{**self.ROW,'id':'b','resetType':'otherLimits','expiresAt':None},{'status':'used'},{'id':'d','status':'expired','expiresAt':NOW-1}]
        self.assertEqual(target.banked_credits({'rateLimitResetCredits':{'availableCount':2,'credits':rows}}),([('a','codexRateLimits',NOW),('b','otherLimits',None)],2))
        self.assertEqual(target.banked_credits({'rateLimitResetCredits':{'availableCount':0}}),([],0))

    def test_a_list_shorter_than_the_count_is_short(self):
        for count,short in [(1,False),(2,True),(None,False)]:
            self.assertEqual(target.banked_credits({'rateLimitResetCredits':{'availableCount':count,'credits':[self.ROW]}}).short,short,count)

    def test_a_reply_that_hides_an_available_resets_id_or_expiry_is_unreadable(self):
        expiry_missing={key:value for key,value in self.ROW.items() if key!='expiresAt'}
        for summary in (None,[],{'availableCount':1},{'availableCount':False,'credits':None},{'credits':[expiry_missing]},
                        {'credits':[{**self.ROW,'id':None}]},{'credits':[{**self.ROW,'id':7}]},{'credits':[{**self.ROW,'expiresAt':'2026-11-06T00:00:00Z'}]}):
            self.assertIsNone(target.banked_credits({'rateLimitResetCredits':summary}),summary)
        self.assertIsNone(target.banked_credits({}))


if __name__=='__main__':
    unittest.main()
