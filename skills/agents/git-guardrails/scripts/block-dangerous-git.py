#!/usr/bin/env python3
"""Deny configured literal Git operations from a Bash PreToolUse event."""

from collections import namedtuple
from functools import lru_cache
import json
from pathlib import PurePath
import re
import shlex
import sys

VALUE_OPTIONS = {'-C', '-c', '--git-dir', '--work-tree', '--namespace', '--config-env', '--super-prefix'}
WRAPPER_VALUE_OPTIONS = {
    'env': {'-a', '--argv0', '-u', '--unset', '-C', '--chdir'}, 'exec': {'-a'}, 'command': set(), 'builtin': set(), 'nohup': set(),
    'time': {'-f', '--format', '-o', '--output'},
    'sudo': {'-u', '--user', '-g', '--group', '-C', '--close-from', '-D', '--chdir', '-h', '--host', '-p', '--prompt', '-R', '--chroot', '-r', '--role', '-t', '--type', '-T', '--command-timeout'},
}
# Words that can stand before a command in the same segment, as in `do git push`.
SHELL_KEYWORDS = {'if', 'then', 'elif', 'else', 'while', 'until', 'do', 'coproc', '!', '{'}


# Commands that store, print, or parse the text they are given. Text that can reach any other command stays checked.
TEXT_COMMANDS = {'awk', 'cat', 'cut', 'gh', 'git', 'grep', 'head', 'jq', 'node', 'python', 'python3', 'rg', 'sed', 'sort', 'tail', 'tee', 'tr', 'uniq', 'wc'}
# A here-document opener whose whole delimiter is one plain, quoted, or escaped word.
HEREDOC = re.compile(r"""<<(?P<dash>-?)[ \t]*(?:'(?P<single>[^'\n]+)'|"(?P<double>[^"\\$`\n]+)"|(?P<escape>\\?)(?P<bare>[^\s;&|()<>'"\\$`]+))(?=[\s;&|()<>]|\Z)""")
# What makes an unquoted here-document more than text: a command substitution, or a line joined to the next.
EXPANSION = re.compile(r'(?<!\\)(?:\\\\)*(?:\$\(|`|\\\n)')
# A `${…}` with nothing nested in it is one token, so that its parentheses and hashes mean nothing. Bash 5.3 runs what `${ …; }` holds.
PARAMETER = r'\$\{(?![\s|])[^{}\'"`\\\n]*\}'
PLAIN = re.compile(r'\$\$|' + PARAMETER + r"""|\\.|'[^']*'|\$'(?:\\.|[^'\\])*'|<<<|[<>]&|&>|>\||[<>]\(|<<|\$\(|\|\||\|&|.""", re.DOTALL)
QUOTED = re.compile(r'\\.|\$\(|.', re.DOTALL)
BACKTICKS = re.compile(r'`((?:\\.|[^`\\])*)`?', re.DOTALL)
# Assignments and redirects that stand before a command name.
PREFIXES = re.compile(r'(?:(?:\w+(?:\[\S*?\])?\+?=|\d*[<>]+[&|]?[ \t]*)\S*\s+)*')
# The words after `gh` that hand its input to a shell.
GH_OPTIONS = r'(?:(?:-[^\s=]*=\S*|-\w[^\s=]+|(?:-\w|--[\w-]+) \S+) )*'
GH_SSH = re.compile(GH_OPTIONS + '(?:codespace|cs) ' + GH_OPTIONS + r'ssh\b')
GROUPS = {'{', 'if', 'while', 'until', 'for', 'select'}
GROUP_ENDS = {'}', 'done', 'fi'}
SHELLS = {'bash', 'sh', 'zsh'}
SEPARATORS = {';', '&', '|', '||', '|&', '\n', ')'}


# What an open parenthesis restores when it closes, its position and token, and whether a text command takes what it holds.
Scope = namedtuple('Scope', 'start before piped quoted opened opener inert')


def ends_word(token):
    """Whether a `#` after this token starts a comment."""
    return token[0] != '\\' and token[-1] in ' \t\r\n;&|()<>'


def split_heredocs(command):
    """Return the command without its here-document texts, and the scripts a shell can run from those texts."""
    if '<<' not in command:
        return command, []
    texts = []  # Each text, whether something other than a text command receives it, and whether the shell expands commands in it.
    doubt = False  # Whether any text can reach something else, because the scanner can't tell.
    result = []
    shape = []  # The same tokens, with `_` for the whitespace inside a word, so that splitting gives shell words.
    outer = []  # A scope for each open parenthesis.
    waiting = []  # Here-documents opened on this line, whose text starts on the next, and whether a shell may read it directly.
    start = index = 0  # Where the current command begins in result, and the position in command.
    documents = before = 0  # Here-documents opened so far, and how many of them opened before the current pipeline.
    groups = []  # For each open group: how many here-documents opened before it.
    piped = quoted = False

    def words():
        found = ''.join(shape[start:]).split()
        while found and not piped and found[0] in SHELL_KEYWORDS:
            found.pop(0)
        return PREFIXES.sub('', ' '.join(found) + ' ', count=1).split()

    def takes_text():
        found = words() or ['']
        name = PurePath(re.split('[<>]', found[0])[0]).name
        return name in TEXT_COMMANDS and not (name == 'gh' and GH_SSH.match(' '.join(found[1:])))

    def leaks():
        return piped and documents > before and bool(words()) and not takes_text()

    while index < len(command):
        token = (QUOTED if quoted else PLAIN).match(command, index)[0]
        if token in ['`', '<(', '>(']:
            doubt = True
        if token == '\\\n':
            index += 2
            continue
        if token == '"':
            quoted = not quoted
        elif token == '$(' or (token in ['(', '<(', '>('] and not quoted):
            if waiting or re.compile(r'\(\s*\)').match(command, index):
                doubt = True
            inert = takes_text() if token == '$(' else SHELL_KEYWORDS.issuperset(''.join(shape[start:]).split())
            opener = '((' if command.startswith('(', index + len(token)) else token
            outer.append(Scope(start, before, piped, quoted, len(result), opener, inert))
            result.append(token)
            shape.append(token)
            index += len(token)
            start, piped, quoted = len(result), False, False
            continue
        elif quoted:
            pass
        elif token == '#' and (not result or ends_word(result[-1])):
            index += len(command[index:].split('\n', 1)[0])
            continue
        elif token == '<<' and any(scope.opener == '((' for scope in outer):
            pass  # A shift. When Bash reads `((` again as commands instead, the text counts as commands here too.
        elif token == '<<':
            heredoc = HEREDOC.match(command, index)
            if not heredoc:
                return command, []
            waiting.append((heredoc, not takes_text()))
            documents += 1
        elif token in SEPARATORS:
            if waiting and token == ')':
                doubt = True
            if token == '\n' and waiting:
                # What a quoted "$(…)" prints is one word, which only a shell around it runs.
                around = [PurePath(re.sub(r'[\\\'"]', '', word)).name for scope in outer for word in ''.join(shape[scope.start:scope.opened]).split()]
                hidden = any(scope.quoted for scope in outer) and SHELLS.isdisjoint(around)
                for heredoc, reads in waiting:
                    delimiter = heredoc['single'] or heredoc['double'] or heredoc['bare']
                    # Inside $(…) and <(…), Bash also ends the text at a line that starts with the delimiter and holds a parenthesis.
                    closing = r'(?:$|([^\n]*\)))' if any(scope.opener in ['$(', '<(', '>('] for scope in outer) else '$'
                    end = re.compile('^' + '\\t*' * bool(heredoc['dash']) + re.escape(delimiter) + closing, re.MULTILINE).search(command, index)
                    expands = heredoc['bare'] and not heredoc['escape']
                    # A backslash that ends an expanded line joins the delimiter to it, so the text goes on.
                    if not end or (expands and re.search(r'(?<!\\)(?:\\\\)*\\\n\Z', command[index:end.start()])):
                        return command, []
                    if reads or not hidden:
                        texts.append((command[index:end.start()], reads or not all(scope.inert for scope in outer), expands and EXPANSION.search(command, index, end.start())))
                    # The newline that ends the text, or the character before what an early ending leaves, is skipped below.
                    index = end.start(1) - 1 if end.lastindex else end.end()
                waiting = []
            doubt = doubt or leaks()
            if token == ')' and outer:
                # This can be the end of a pattern, as in `$(case x in x) …`.
                doubt = doubt or words()[:1] == ['case']
                start, before, piped, quoted, opened, *_ = outer.pop()
                shape[opened:] = '_' * (len(result) - opened)
            elif token != '\n' or ''.join(shape[start:]).strip():
                pipe = token in ['|', '|&']
                for word in re.findall(r'[<>]|[^\s<>]+', ''.join(shape[start:])):
                    if word in ['case', 'function']:
                        doubt = True
                    if word in GROUPS:
                        groups.append(before)
                    elif word in GROUP_ENDS:
                        before = groups.pop() if groups else 0
                    if word not in SHELL_KEYWORDS:
                        break
                if not pipe:
                    before = documents
                start, piped = len(result) + 1, pipe
        # `segments` would end `$'…'` at an escaped quote, so leave its escapes out.
        result.append(re.sub(r'\\.', '', token) if token[:2] == "$'" else token)
        shape.append(token if token.isspace() and not quoted else re.sub(r'\s', '_', token))
        index += len(token)
    doubt = doubt or bool(outer) or leaks()
    scripts = [text for text, runs, _ in texts if runs or doubt]
    # In expanded text, quotes mean nothing around a `$(…)`, and backticks hold commands unless a backslash escapes them.
    scripts += [re.sub('[\'"]', '', re.sub(r'\\[`$\\]', '_', text)).replace('`', '\n') for text, _, expands in texts if expands]
    # The quotes inside a `$(…)` do count, as in `$(git commit -m "Fix #12" && git push)`.
    scripts += [script for text, _, expands in texts if expands for script in substitutions(text)]
    return ''.join(result), scripts


def substitutions(text):
    """Yield the commands in each `$(…)` and pair of backticks in expanded text."""
    quoted = []  # For each open parenthesis: whether a double quote is open in it.
    start = index = 0
    while index < len(text):
        token = (PLAIN if quoted and not quoted[-1] else QUOTED).match(text, index)[0]
        if token == '`':
            token, script = BACKTICKS.match(text, index).group(0, 1)
            yield script.replace('\\`', '\n')
        elif token == '#' and quoted and not quoted[-1] and ends_word(previous):
            token = text[index:].split('\n', 1)[0]
        elif token == '$(' or (token in ['(', '<(', '>('] and quoted and not quoted[-1]):
            if not quoted:
                start = index + len(token)
            quoted.append(False)
        elif quoted and token == '"':
            quoted[-1] = not quoted[-1]
        elif quoted and token == ')' and not quoted[-1]:
            quoted.pop()
            if not quoted:
                yield text[start:index]
        if token != '\\\n':
            previous = token
        index += len(token)
    if quoted:
        yield text[start:]


def without_comments(command):
    """Preserve shell word boundaries while removing literal comments."""
    result = []
    quote = None
    word_start = True
    index = 0
    while index < len(command):
        character = command[index]
        if character == '\\' and quote != "'" and index + 1 < len(command):
            following = command[index + 1]
            if following != '\n':
                result.extend([character, following])
                word_start = False
            index += 2
            continue
        if quote:
            result.append(character)
            if character == quote:
                quote = None
        elif character in ["'", '"']:
            quote = character
            word_start = False
            result.append(character)
        elif character == '#' and word_start:
            while index < len(command) and command[index] != '\n':
                index += 1
            continue
        else:
            result.append(character)
            word_start = character in ' \t\r\n;&|()<>'
        index += 1
    return ''.join(result)


def segments(command):
    lexer = shlex.shlex(without_comments(command), posix=True, punctuation_chars=';&|()\n')
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    lexer.commenters = ''
    current = []
    for token in lexer:
        if re.fullmatch(r'[;&|()\n]+', token):
            if current:
                yield current
                current = []
        else:
            current.append(token)
    if current:
        yield current


def takes_next_word(flag, value_options):
    """In a short cluster, the first value option takes the rest of the word, or the next word when it comes last."""
    if flag.startswith('--'):
        return flag in value_options
    taking = [index for index, letter in enumerate(flag) if '-' + letter in value_options]
    return bool(taking) and taking[0] == len(flag) - 1


def operation(words):
    words = list(words)
    while words:
        word = words[0]
        wrapper = PurePath(word).name
        if word in SHELL_KEYWORDS or re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*=.*', word, re.DOTALL):
            words.pop(0)
        elif wrapper in WRAPPER_VALUE_OPTIONS:
            words.pop(0)
            while words and words[0].startswith('-'):
                if takes_next_word(words.pop(0), WRAPPER_VALUE_OPTIONS[wrapper]) and words:
                    words.pop(0)
        else:
            break
    if not words:
        return None
    executable = PurePath(words[0]).name
    if executable in SHELLS:
        for index, word in enumerate(words[1:], 1):
            if re.fullmatch(r'-[A-Za-z]*c[A-Za-z]*', word):
                return denied(words[index + 1]) if index + 1 < len(words) else 'unrecognized shell command'
    if executable != 'git':
        return None
    index = 1
    while index < len(words) and words[index].startswith('-'):
        flag = words[index]
        if flag == '--':
            index += 1
            break
        index += 2 if flag in VALUE_OPTIONS else 1
    if index >= len(words):
        return None
    verb, arguments = words[index], words[index + 1:]
    if verb == 'push':
        return 'git push'
    if verb == 'reset' and '--hard' in arguments:
        return 'git reset --hard'
    if verb == 'clean' and any(flag == '--force' or (flag.startswith('-') and not flag.startswith('--') and 'f' in flag[1:]) for flag in arguments):
        return 'forced git clean'
    if verb == 'branch':
        short = ''.join(flag[1:] for flag in arguments if flag.startswith('-') and not flag.startswith('--'))
        deleting = 'd' in short or '--delete' in arguments
        forced = 'f' in short or '--force' in arguments
        if 'D' in short or (deleting and forced):
            return 'forced branch deletion'
    if verb == 'restore':
        options = arguments[:arguments.index('--')] if '--' in arguments else arguments
        flags = {word for word in options if word.startswith('-')}
        if flags and flags <= {'--staged', '-S'}:
            return None
    if verb in ['checkout', 'restore']:
        paths = arguments[arguments.index('--') + 1:] if '--' in arguments else arguments
        if any(path in ['.', ':/'] or path.startswith('./') for path in paths):
            return 'bulk working-tree restore'
    return None


def first_reason(command):
    return next(filter(None, map(operation, segments(command))), None)


@lru_cache(maxsize=None)
def denied(command):
    # Read each text apart from the commands, so that a stray quote in it can't hide or break them.
    commands, scripts = split_heredocs(command)
    # Prose without the word can be unreadable as a script, and holds no Git command.
    scripts = [script for script in scripts if 'git' in re.sub(r'[\\\'"\n]', '', script)]
    return first_reason(commands) or next(filter(None, map(script_reason, scripts)), None)


def script_reason(script):
    """Read the script whole as well, because another shell can run what its own here-documents print."""
    try:
        reason = first_reason(script)
    except ValueError:
        reason = None
    return reason or denied(script)


def main():
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict) or not isinstance(event.get('tool_input'), dict):
            raise ValueError('Unrecognized hook event')
        command = event['tool_input'].get('command')
        if not isinstance(command, str):
            raise ValueError('Hook command is not a string')
        reason = denied(command)
    except (ValueError, TypeError, RecursionError):
        reason = 'Git guardrail could not inspect this hook input'
    if reason:
        message = 'BLOCKED by configured guardrail: ' + reason + '. The user has prevented you from doing this.'
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': message}}))
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
