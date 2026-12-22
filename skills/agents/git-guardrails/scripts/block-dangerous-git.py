#!/usr/bin/env python3
"""Deny configured literal Git operations from a Bash PreToolUse event."""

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

# A here-document opener, as in `<<EOF`, `<<-EOF`, or `<<'EOF'`.
HEREDOC = re.compile(r"""<<(?P<dash>-?)[ \t]*(?:(?P<quote>['"])(?P<quoted>[^'"\n]+)(?P=quote)|(?P<escape>\\?)(?P<bare>[\w.+-]+))""")
# Commands that run the text a here-document gives them.
HEREDOC_RUNNERS = {'bash', 'sh', 'zsh', 'dash', 'ksh', 'ssh'}


def heredoc_text(command, start, heredocs):
    """Return what a shell runs in the here-documents after this newline, and the newline that ends them. One that never closes is left in place."""
    substitutions = []
    position = start
    for heredoc in heredocs:
        tabs = '\\t*' if heredoc['dash'] else ''
        end = re.compile('^' + tabs + re.escape(heredoc['quoted'] or heredoc['bare']) + '$', re.MULTILINE).search(command, position + 1)
        if end is None:
            return '', start
        if not heredoc['quote'] and not heredoc['escape']:
            substitutions += re.findall(r'\$\([^()]*\)', command[position:end.start()])
        position = end.end()
    return ''.join('\n' + text for text in substitutions), position


def without_inert_text(command):
    """Preserve shell word boundaries while removing comments and here-document text that no shell runs."""
    result = []
    line = 0
    opened = 0
    heredocs = []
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
        if command.startswith('<<<', index):
            result.append('<<<')
            index += 3
            continue
        heredoc = HEREDOC.match(command, index)
        if heredoc and (not quote or (quote == '"' and '$(' in ''.join(result[opened:]))):
            heredocs.append(heredoc)
            result.append('<<' + (heredoc['quoted'] or heredoc['bare']))
            word_start = False
            index = heredoc.end()
            continue
        if character == '\n':
            if heredocs and not HEREDOC_RUNNERS.intersection(re.split(r'[^\w.+-]+', ''.join(result[line:]))):
                text, index = heredoc_text(command, index, heredocs)
                result.append(text)
            heredocs = []
            line = len(result)
            character = command[index:index + 1]
        if quote:
            result.append(character)
            if character == quote:
                quote = None
        elif character in ["'", '"']:
            quote = character
            opened = len(result)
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
    lexer = shlex.shlex(without_inert_text(command), posix=True, punctuation_chars=';&|()\n')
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
    if executable in ['bash', 'sh', 'zsh']:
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


def denied(command):
    for words in segments(command):
        reason = operation(words)
        if reason:
            return reason
    return None


def main():
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict) or not isinstance(event.get('tool_input'), dict):
            raise ValueError('Unrecognized hook event')
        command = event['tool_input'].get('command')
        if not isinstance(command, str):
            raise ValueError('Hook command is not a string')
        reason = denied(command)
    except (ValueError, TypeError):
        reason = 'Git guardrail could not inspect this hook input'
    if reason:
        message = 'BLOCKED by configured guardrail: ' + reason + '. The user has prevented you from doing this.'
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': message}}))
        print(message, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
