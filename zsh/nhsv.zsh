# NHSV: source from ~/.zshrc.
# Starts after NHSV_IDLE seconds (default 300) idle at the prompt.
typeset -g _NHSV_BIN="${${(%):-%x}:A:h:h}/bin/nhsv"
TMOUT=${NHSV_IDLE:-300}

TRAPALRM() {
    [[ -o interactive && -t 0 && -t 1 ]] || return 0
    zle && zle -I
    "$_NHSV_BIN"
    zle && zle reset-prompt
    return 0
}
