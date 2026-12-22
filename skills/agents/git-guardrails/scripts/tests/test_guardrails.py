import importlib.util
import json
from pathlib import Path
import subprocess
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'block-dangerous-git.py'
spec = importlib.util.spec_from_file_location('guardrails', SCRIPT)
guardrails = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guardrails)


class GitGuardrails(unittest.TestCase):
    def test_literal_dangerous_operations_include_git_options_and_shell_segments(self):
        for command in ['git push origin main', 'git -C /tmp/fixture push', 'git --no-pager push', 'git -c core.pager=cat push', 'git clean -df', 'git clean --force', 'git branch --delete --force feature', 'git branch -d -f feature', 'git branch -df feature', 'git reset --hard HEAD', 'git checkout -- .', 'git restore .', 'echo safe\ngit push', 'echo safe\n\ngit push', 'true && git push', 'env MODE=fixture git push', 'bash -c "git push origin main"', 'bash -lc "git push origin main"']:
            with self.subTest(command=command):
                self.assertIsNotNone(guardrails.denied(command))

    def test_operations_behind_shell_keywords_and_prefixes_are_denied(self):
        for command in ['if true; then git push; fi', 'if git push; then echo done; fi', 'for b in a b; do git push origin $b; done', 'while read b; do git branch -D $b; done', '! git push', '{ git push; }', 'time git push', 'time -p git push', 'sudo git push', 'sudo -u deploy git push', 'nohup git push &', 'if sudo env MODE=fixture git push; then :; fi', 'if true; then MODE=fixture git push; fi',
            'if a; then b; elif git push; then c; else d; fi', 'if a; then b; else git push; fi', 'until git push; do sleep 1; done', 'coproc git push', 'time { git push; }', 'time -o log git push', '/usr/bin/sudo git push',
            'sudo -nu deploy git push', 'sudo -udeploy git push', 'sudo --user deploy -g staff -R /x --role r git push', 'env -iu NAME git push']:
            with self.subTest(command=command):
                self.assertIsNotNone(guardrails.denied(command))
        for command in ['echo do git push', 'if git status; then git diff; fi', 'sudo -u git push']:
            with self.subTest(command=command):
                self.assertIsNone(guardrails.denied(command))

    def test_here_document_text_is_allowed_when_only_text_commands_receive_it(self):
        for command in ["cat > notes.md <<'EOF'\nif ok; then git push; fi\nEOF", "git commit -F - <<'EOF'\nDon't run git push\nEOF", 'cat <<-EOF > a\n\tgit push\n\tEOF', 'cat <<A <<"B"\ngit push\nA\ngit push\nB', 'cat > deploy.sh <<\\EOF\n$(git push)\nEOF',
                        "cat << 'END-1.x+' > a\ngit push\nEND-1.x+", "cat <<'; git push; #'\nnotes\n; git push; #", 'cat > a <<EOF\nRun \\`git push\\` or \\$(git push)\nEOF', "bash setup.sh\ncat > a <<'EOF'\ngit push\nEOF", 'cat > a <<A\nnotes\nA\ncat > b <<B\ngit push\nB',
                        "git commit -m \"$(cat <<'EOF'\n\"Don't\" run git push\nEOF\n)\"", "cat <<'EOF' | grep bash\ngit push\nEOF", "cat <<'EOF' 2>&1 |\ngit push\nEOF\n\ntail -1", "A=1 python3 - <<'EOF' # don't\nDon't\nEOF", "cat a#b 2>&1 <<'EOF' || true\ngit push\nEOF", "if true; then cat <<'EOF'; fi\ngit push\nEOF", "(cat <<'EOF'\ngit push\nEOF\n)", "cat 'a' \"b\" \\' <<'EOF'\ngit push\nEOF",
                        "echo x | rev\ncat>a <<'EOF'\ngit push\nEOF\necho x | rev", "cat <<'EOF' | \\\n grep x\ngit push\nEOF", "{ echo x; } | rev; cat <<'EOF'\ngit push\nEOF", 'cat <<EOF\n$HOME git push\nEOF', "cat <<'EOF' | # count\ngit push\nEOF\nwc -w",
                        "A=\"b c\" >a cat <<'EOF'\ngit push\nEOF", "cat <<'EOF'\ngit push\nEOF\n{ echo x; } | rev", "cat <<'EOF'\ngit push\nEOF\nif true; then echo x; fi | rev", "cat <<'EOF'\ngit push\nEOF\n! { echo x; } | rev",
                        "cat <<'EOF'\nEOF)\ngit push\nEOF",
                        "find . \\( -name a -o -name b \\)\ncat > a <<'EOF'\ngit push\nEOF",
                        "tr a b <<<c\ncat > a <<'EOF'\ngit push\nEOF",
                        "cat $(cat <<'EOF'\ngit push\nEOF)",
                        "cat <<EOF\nThe $(date) isn't git\nEOF",
                        'cat <<EOF\n$(git log --format="it\'s %h (#" -1) isn\'t "git push"\nEOF',
                        "cat <<EOF\n$(\n# don't (fetch\ngit log -1\n)\nIt's git\nEOF",
                        "cat <<EOF\n$(git show a#b) isn't\nEOF",
                        "cat <<EOF\n$(basename $(git remote get-url origin)#readme)\nIt's done\nEOF",
                        "cat <<EOF\n`date` isn't git or `jj`\nEOF",
                        "cat <<EOF\n$(git log -1 --format=%s | tr -d '`')\n$(git rev-parse HEAD)\nEOF",
                        "cat <<EOF\n$(git log -1 -- a\\ #1) isn't\nEOF",
                        "cat <<EOF\n$(git status \\\n# `git status` doesn't write\n) isn't\nEOF",
                        "cat <<EOF\n`basename \\`git rev-parse --show-toplevel\\``\nEOF",
                        "cat <<EOF\nC:\\\\\nEOF\ncat <<'EOF'\nDon't git push\nEOF",
                        "cat <<'EOF'\nrun \\\nEOF\ncat <<'EOF'\nDon't git push\nEOF",
                        "cat <<EOF\n$(date)\n\\`git push\\` is blocked\nEOF",
                        "cat >| a <<'EOF'\ngit push\nEOF",
                        "gh pr create --title 'Fix ssh login' --body-file - <<'EOF'\ngit push\nEOF",
                        "gh repo clone cs ssh <<'EOF'\ngit push\nEOF",
                        "cat \"a; b # c\" <<'EOF'\ngit push\nEOF",
                        "cat>a=b <<'EOF'\ngit push\nEOF",
                        "gh cs view -c ssh <<'EOF'\ngit push\nEOF",
                        "${BINDIR:=/bin}/cat <<'EOF'\ngit push\nEOF",
                        "LC_ALL=${LC_ALL:-$LANG} P=a$ >${DEST:-$PWD/out} cat <<'EOF'\ngit push\nEOF",
                        'A="$PWD"/git B=$(pwd)/git C+=:"$(pwd)${x}" D=$? cat <<EOF\ngit push\nEOF',
                        "(cat <<'EOF'\nEOF)\ngit push\nEOF\n)",
                        "cat <<'\tEOF'\ngit push\n\tEOF",
                        "x=$(date)\n{ cat <<'EOF'\ngit push\nEOF\n}",
                        "cat <<'EOF'\ngit push\nEOF\n>case\n",
                        'echo "a <<EOF\nb"',
                        "(if cat <<'EOF'\ngit push\nEOF\nthen true; fi)",
                        "echo $((1<<2))\ncat <<'EOF'\ngit push\nEOF",
                        "bash <<'EOF'\nexit\nEOF\ncat > a <<'EOF'\ngit push\nEOF",
                        "BODY=\"$(cat <<'EOF'\ngit push\nEOF\n)\"\ngh pr create --body \"$BODY\"",
                        "x=\"$(cat <<'EOF'\nnotes\n)\"",
                        "M=1\ncase $M in x) true;; esac\ncat > a <<'EOF'\nDon't\nEOF",
                        "bash <<'EOF'\necho \"Don't\"\nEOF\ncat > a <<'EOF'\nDon't\nEOF",
                        "cat \"$(cat <<'E)'\ngit push\nE)\n)\"",
                        "cat $(cat <<'E'\nEnsure a\ngit push\nE\n)",
                        "cat ${x%(*} \"${x# (}\" <<'EOF'\ngit push\nEOF",
                        "$HOME/bin/python3 - <<'EOF'\ngit push\nEOF"]:
            with self.subTest(command=command):
                self.assertIsNone(guardrails.denied(command))
                self.assertIsNotNone(guardrails.denied(command + '\ngit push'))

    def test_here_document_text_is_checked_when_another_command_can_receive_it(self):
        for command in ["bash <<'EOF'\ngit push\nEOF", 'ssh host <<EOF\ngit push\nEOF', "sudo -s <<'EOF'\ngit push\nEOF", "source /dev/stdin <<'EOF'\ngit push\nEOF", "$SHELL <<'EOF'\ngit push\nEOF", "while read -r c; do $c; done <<'EOF'\ngit push\nEOF",
                        "cat <<'EOF' | sudo /bin/sh\ngit push\nEOF", "cat <<'EOF' |& sh\ngit push\nEOF", "cat <<'EOF' |\ngit push\nEOF\nsh", "{ cat <<'EOF'\ngit push\nEOF\n} | sh", "(cat <<'EOF'\ngit push\nEOF\n) | sh; true", "cat <<'EOF' | { sh; }\ngit push\nEOF", "cat <<'EOF' | (sh)\ngit push\nEOF", "cat <<'EOF' > >(sh)\ngit push\nEOF", "{ cat <<'EOF'\ngit push\nEOF\n} > >(sh)", "cat <<'EOF' |\ngit push\nEOF\n(sh)", "cat <<'EOF' | cat | sh\ngit push\nEOF", "tee <<'EOF' \\ # | sh\ngit push\nEOF", "if true; then cat <<'EOF'\ngit push\nEOF\nfi | sh", "f ( ) {\ncat <<'EOF'\ngit push\nEOF\n}\nf | sh", "{\ncat <<'EOF'\ngit push\nEOF\n}</dev/null | sh", "function f {\ncat <<'EOF'\ngit push\nEOF\n}\n$(f)", "case a in a) cat <<'EOF'\ngit push\nEOF\nesac | sh", "{\ncat <<'EOF'\ngit push\nEOF\necho {\n} | sh",
                        "gh codespace ssh -c box -- bash -s <<'EOF'\ngit push\nEOF",
                        'REPO="$PWD"/git bash <<EOF\ngit push\nEOF',
                        "D=$(pwd)/git bash <<'EOF'\ngit push\nEOF",
                        "PATH+=:/opt/node bash <<'EOF'\ngit push\nEOF",
                        "A=${x:-\"b\"}/git bash <<'EOF'\ngit push\nEOF",
                        "((cat <<'EOF'\ngit push\nEOF\n) | cat)",
                        "sh >| cat <<'EOF'\ngit push\nEOF",
                        ">| cat sh <<'EOF'\ngit push\nEOF",
                        "gh -cbox cs -c box --repo=a/b ssh <<'EOF'\ngit push\nEOF",
                        "A=\"a $(echo b) c\"/git bash <<'EOF'\ngit push\nEOF",
                        "a[0]=/bin/git bash <<'EOF'\ngit push\nEOF",
                        "{\ncat <<'EOF'\ngit push\nEOF\nx=1\n} | sh",
                        "(cat <<'EOF'\ngit push\nEOF\n: ${x%%(*}) | sh",
                        "(cat <<'EOF'\ngit push\nEOF\n: ${x%)*}\n) | sh",
                        "cat <<'EOF' ${x/ #/} | sh\ngit push\nEOF",
                        "(cat <<'EOF'\ngit push\nEOF\n: ${x%%(${y}*}\n) | sh",
                        "{ tee <<'EOF' $${a| sh; }\ngit push\nEOF",
                        "A='x cat ' bash <<'EOF'\ngit push\nEOF",
                        "cat <<'EOF' |\ngit push\nEOF\ncat <(sh)",
                        "gh cs --repo a/b ssh -- bash -s <<'EOF'\ngit push\nEOF",
                        "'/bin/bash' -c \"$(cat <<'EOF'\ngit push\nEOF\n)\"",
                        "bash -c \"$(printf %s \"$(cat <<'EOF'\ngit push\nEOF\n)\")\"",
                        "bash <<'EOF'\ng'i't push\nEOF",
                        "out=\"$(ssh host <<'EOF'\ngit push\nEOF\n)\"",
                        "bash <<'A' | sh\ncat <<'EOF'\ngit push\nEOF\nA",
                        "x=$(case a in a) cat <<'EOF'\ngit push\nEOF\n;; esac)\nbash -c \"$x\"",
                        "cat <<'EOF' | cat ${ cat | sh; }\ngit push\nEOF",
                        "{ { true; }; cat <<'EOF'\ngit push\nEOF\n} | sh", "A=$(echo cat ) sh <<'EOF'\ngit push\nEOF", "A=\"$(echo \" cat \")\" sh <<'EOF'\ngit push\nEOF", "echo x | (cat <<'EOF'\ngit push\nEOF\n) | sh", "cat <<'EOF' |\ngit push\nEOF\n{ head -0; sh; }",
                        "eval $(cat <<'EOF'\ngit push\nEOF\n)", "$(cat <<'EOF'\ngit push\nEOF\n)", "bash -c \"$(cat <<'EOF'\ngit push\nEOF\n)\"", "bash <(cat <<'EOF'\ngit push\nEOF\n)", "x=(cat <<'EOF'\ngit push\nEOF\n)", "bash -s \"a\nb\" <<'EOF'\ngit push\nEOF", "bash -s \"\ncat \" <<'EOF'\ngit push\nEOF", "cat `sh <<'EOF'\ngit push\nEOF\n`"]:
            with self.subTest(command=command):
                self.assertIsNotNone(guardrails.denied(command))

    def test_commands_around_and_inside_a_here_document_are_checked(self):
        for command in ['cat <<EOF && git push\nnotes\nEOF', 'cat <<EOF\nnever closed\ngit push', 'cat <<A <<B\nnotes\nA\ngit push', 'cat <<EOF\n$(git push)\nEOF', 'cat <<EOF\n$(git push origin "$(git branch --show-current)")\nEOF', 'cat <<EOF\n`cd app && git push origin main`\nEOF', 'cat <<EOF\n$(git pu\\\nsh)\nEOF', 'cat <<EOF\nE\\\nOF\ngit push\nEOF',
                        'cat <<EOF\'X\'\nnotes\nEOFX\ngit push\nEOF', "echo '<<EOF'\ngit push\nEOF", 'echo "<<EOF"\ngit push\nEOF', 'cat "$(cat a) <<EOF"\ngit push\nEOF', 'cat <<<EOF\ngit push\nEOF', 'cat a # <<EOF\ngit push\nEOF', 'echo $((1<<EOF))\ngit push\nEOF', 'cat $((1<<EOF))\ngit push\nEOF', "cat $(cat <<'EOF')\ngit push\nEOF",
                        "git commit -m \"$(cat <<'EOF'\nnotes\nEOF)\" && git push\ngit commit -m \"$(cat <<'EOF'\nnotes\nEOF\n)\"",
                        "git commit -m \"$(cat <<'EOF'\nnotes\nEOF 2>/dev/null)\" && git push\ngit commit -m \"$(cat <<'EOF'\nnotes\nEOF\n)\"",
                        "x=\"$(cat <<EOF\nEOFtrue)\"\ngit push\ny=\"$(cat <<EOF\nEOF\n)\"",
                        "cat $(cat <<'EOF'\nnotes\nEOF); git push; (true)\n: ${x%)${y}*}",
                        "cat $(cat <<-'EOF'\nnotes\n\tEOF )\ngit push\ncat $(cat <<'EOF'\nnotes\nEOF\n)",
                        "cat $(cat <<'E)'\nnotes\nE)); git push; (echo E)\n)",
                        "M=1\ncase $M in x) true;; esac\ncat > a <<'EOF'\n\tEOF\nDon't\nEOF\ngit push\ncat > b <<'EOF'\nIt's\nEOF",
                        "bash <<-\\A <<\"B\"\n\tA\nDon't\nB\ngit push\nbash <<EOF\nIt's\nEOF",
                        "# Use <<'EOF' here\nbash <<EOF\nDon't\nEOF\ngit push\nbash <<EOF\nIt's\nEOF",
                        "echo $((1<<2))\nbash <<EOF\nDon't\nEOF\ngit push\nbash <<EOF\nIt's\nEOF",
                        "echo `date` $'a'\ncat <<EOF\nDon't\nEOF\ngit push\ncat <<EOF\nIt's\nEOF",
                        "cat <(date)\ncat <<EOF\nDon't\nEOF\ngit push\ncat <<EOF\nIt's\nEOF",
                        "git commit -m \"$(cat <<'EOF'\nA \" here\nEOF)\" && git push\ngit commit -m \"$(cat <<'EOF'\nA \" there\nEOF\n)\"",
                        "x=\"$(cat <<'EOF'\nnotes\nEOF)\"\nbash <<EOF\nEOF's end\nEOF\ngit push\ncat <<EOF\nIt's\nEOF",
                        "cat $'\\' <<EOF '\ngit push\nEOF",
                        "echo $'it\\'s' $'a\\\\'\ngit push\ncat <<EOF\nIt's\nEOF",
                        "tr a b <<<c\nbash <<EOF\nDon't\nEOF\ngit push\nbash <<EOF\nIt's\nEOF",
                        "x=\"$(find . \\( -name a \\))\"\ncat <<'EOF'\nDon't\nEOF\ngit push\ncat <<'EOF'\nIt's\nEOF",
                        "bash <<'A'\ncat <<'EOF'\nDon't\nEOF\ngit push\ncat <<'EOF'\nIt's\nEOF\nA",
                        "diff a <(cat <<'EOF'\nDon't\nEOF)\ngit push\ncat <<'EOF'\nIt's\nEOF",
                        "date > >(cat <<'EOF'\nDon't\nEOF)\ngit push\ncat <<'EOF'\nIt's\nEOF",
                        "cat <<EOF\nDon't $(git push) it's\nEOF",
                        "cat <<EOF\nDon't\n`git push`\nEOF",
                        'cat <<EOF\nDon\'t $(git commit -am "Fix #12" && git push) it\'s\nEOF',
                        'cat <<EOF\n$(git commit -m "$(date) (a)" -m "#1" && git push)\nEOF',
                        'cat <<EOF\n$( (true); echo $(date); diff <(date) b > >(cat); git -C "My (old) Project" push | tail -1)\nEOF',
                        'cat <<EOF\n$(git -C "a)" push)\nEOF',
                        'cat <<EOF\n$(cat <<X\n(a\nX\ngit -C "a b" push)\nEOF',
                        "cat <<EOF\n$(git -C 'a)' push)\nEOF",
                        'cat <<EOF\nIt\'s `git -c user.name="Release Bot" push`\nEOF',
                        'cat <<EOF\n$(\n# 1) Publish\ngit -C "My Project" push\n)\nEOF',
                        'cat <<EOF\n$(echo `git -C "a b" push`)\nEOF',
                        'cat <<EOF\n$(echo "$(git -C "a b" push)")\nEOF',
                        'cat <<EOF\n`echo \\`git -C "a b" push\\``\nEOF',
                        "cat > a <<EOF\nrun \\\nEOF\ncat > b <<'B'\ncat > c <<EOF\n1\nEOF\ngit push\nB",
                        "cat <<EOF\nDon't \\\\`git push`\nEOF",
                        "cat <<'EOF' $(\ngit push\nEOF\n)\nEOF"]:
            with self.subTest(command=command):
                self.assertIsNotNone(guardrails.denied(command))
        self.assertIsNone(guardrails.denied("cat <<EOF\n$(printf '%s' 'a)b')\nEOF"))

    def test_unstaging_is_allowed_but_restoring_the_working_tree_is_not(self):
        for command in ['git restore --staged .', 'git restore -S .', 'git restore --staged -- .']:
            with self.subTest(command=command):
                self.assertIsNone(guardrails.denied(command))
        for command in ['git restore --staged --worktree .', 'git restore --staged --work .', 'git restore -SW .', 'git restore --source HEAD .', 'git restore -sSTABLE .', 'git restore -- --staged .']:
            with self.subTest(command=command):
                self.assertIsNotNone(guardrails.denied(command))

    def test_quoted_mentions_and_read_only_git_commands_are_allowed(self):
        for command in ['echo "git push is denied"', 'git status --short', 'git -C /tmp/fixture diff --check', 'git clean -n', 'git branch --list', 'printf "%s" "git reset --hard"', 'git log --format="git push"']:
            with self.subTest(command=command):
                self.assertIsNone(guardrails.denied(command))

    def test_comments_keep_the_following_command_boundary(self):
        for command in ['echo safe # note\ngit push', '# note\ngit reset --hard', 'echo tag#value; git push', 'git pu\\\nsh', 'env -C /tmp git push', 'exec -a fixture git push']:
            with self.subTest(command=command):
                self.assertIsNotNone(guardrails.denied(command))

    def test_comment_text_and_quoted_hashes_are_not_executed(self):
        for command in ['echo safe # git push', 'echo "# git push"', 'echo "first\n# git push\nlast"', 'printf "%s" escaped\\#text', 'git log --format="# field"']:
            with self.subTest(command=command):
                self.assertIsNone(guardrails.denied(command))

    def test_both_hosts_receive_same_structured_denial_without_command_arguments(self):
        for host in ['codex', 'claude-code']:
            event={'session_id':'fixture','tool_name':'Bash','tool_input':{'command':'git push origin https://example.invalid/PRIVATE'}}
            result=subprocess.run(['python3',str(SCRIPT)],input=json.dumps(event),text=True,capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(json.loads(result.stdout)['hookSpecificOutput']['permissionDecision'],'deny')
            self.assertNotIn('PRIVATE',result.stdout+result.stderr)

    def test_malformed_input_fails_clearly_instead_of_allowing(self):
        for payload in ['not json', '[]', '{"tool_input":null}', '{"tool_input":{"command":[]}}']:
            result=subprocess.run(['python3',str(SCRIPT)],input=payload,text=True,capture_output=True)
            self.assertEqual(result.returncode,2)
            self.assertEqual(json.loads(result.stdout)['hookSpecificOutput']['permissionDecision'],'deny')


if __name__ == '__main__':
    unittest.main()
