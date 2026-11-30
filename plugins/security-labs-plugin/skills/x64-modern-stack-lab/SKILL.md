---
name: x64-modern-stack-lab
description: Progressive lab track for stack overflows on a modern x86-64 Linux stack - checksec triage, 64-bit ret2win, NX with ret2libc, stack canaries, PIE and ASLR with an info leak, and awareness of CET/shadow stacks and hardening. Use when the user wants to practise or understand how stack exploitation works against 2026 default mitigations, asks about checksec, pwntools, RIP control on x86-64, pop rdi gadgets, canary leaks, PIE bypass concepts, or follows up on the x86-ret2win-lab skill. Educational and CTF use on self-built lab binaries only.
---

# Modern x86-64 stack lab (2026 defaults)

Follow-up to the `x86-ret2win-lab` skill (32-bit, no protections). Background and the reasons the old lab no longer works by default are in the conversation and in the cache file `bc-security-linux-x86-buffer-overflow-walkthrough-2026-10-12.json` (under `C:\Users\NielsWeistra\.itl\braincell-cache\`).

## Scope and rules
- Lab only: a Linux VM the user owns, running binaries they compile themselves from the sources below. No third-party or production targets, no real software.
- Enable exactly one new mitigation per level so the user sees what each one stops and what is needed to get around it in a controlled setting.
- Walk one step at a time, ask for the user's output, have them predict the result first. Never reuse addresses; derive them on their build.
- Say clearly when a step is untested or version dependent (glibc, GCC, kernel).

## Tooling
```
sudo apt-get install gdb gcc build-essential python3-pip
pip install pwntools ROPgadget
# one of: pwndbg, GEF, or PEDA (PEDA is aging; pwndbg or GEF recommended in 2026)
checksec --file=./binary        # or: pwn checksec ./binary
```
ASLR control: `setarch -R ./binary` runs one process without ASLR (no sudo). System wide: `echo 0 | sudo tee /proc/sys/kernel/randomize_va_space`.

## Step zero for every binary: triage
1. `checksec` - note RELRO, canary, NX, PIE, and (if shown) CET (IBT/SHSTK; also `readelf -n ./binary` for `x86 feature: IBT, SHSTK`).
2. Crash it with a cyclic pattern and decide which bug class it is: is the crashing RIP your input, or is the saved return address on the stack your input? If neither, it is not a stack smash (NULL deref, UAF, heap bug) and this skill does not apply.

## x86-64 differences to teach first
- Arguments go in registers: `rdi, rsi, rdx, rcx, r8, r9`. To call `func(arg)` you need a gadget like `pop rdi; ret`.
- Addresses contain NUL bytes (`0x00007f...`, `0x0000555...`). `strcpy`/`gets`-style copies stop at NUL, so the lab uses `read()`.
- A non-canonical return address faults at the `ret` itself, so RIP does NOT show your pattern. Read the pattern from the stack: `x/gx $rsp` then `cyclic_find` on the low 4 bytes (pwntools) or `pattern offset` with the value at `rsp`.
- Stack alignment: calls into libc (`printf`, `system`) can crash on `movaps` if RSP is not 16-byte aligned at the call. Fix by adding one extra `ret` gadget before the target.

## Level 1 - 64-bit ret2win, no mitigations
`l1.c`
```c
#include <stdio.h>
#include <unistd.h>
void win(void) { puts("You WIN!"); }
void vuln(void)
{
    char buf[64];
    read(0, buf, 512);
}
int main(void) { vuln(); return 0; }
```
Build: `gcc -O0 -fno-stack-protector -no-pie -z execstack -o l1 l1.c`
Tasks: find offset (expect 72 = 64 + saved RBP, check on the user's build), get `win` via `p win`, send `offset * b"A" + [ret gadget] + p64(win)` with pwntools:
```python
from pwn import *
elf = context.binary = ELF('./l1')
io = process('./l1')
rop_ret = 0  # address of a lone 'ret' from: ROPgadget --binary l1 | grep ': ret$'
io.send(b'A'*OFFSET + p64(rop_ret) + p64(elf.sym['win']))
io.interactive()
```

## Level 2 - NX enabled (default) and ret2libc
Rebuild without `-z execstack`: `gcc -O0 -fno-stack-protector -no-pie -o l2 l2.c`, use the same source plus a call to `puts`/`printf`.
Teach: NX only blocks running code on the stack. Existing code (win, libc) still runs. Lab sequence:
1. Run with ASLR off (`setarch -R`) so libc has a fixed base; find `system` and the string `"/bin/sh"` inside libc (`pwntools: libc.sym['system']`, `next(libc.search(b'/bin/sh'))`).
2. Build `pop rdi; ret` + `/bin/sh` address + (`ret` for alignment) + `system`.
3. Then turn ASLR on and show why the same payload fails (libc base changes per run). That motivates the leak in level 4.

## Level 3 - stack canary
Build: `gcc -O0 -fstack-protector-strong -no-pie -o l3 l3.c`
Source: like level 1 but the function echoes what it read with `printf("%s")` before returning (a deliberate lab info leak).
Teach:
- The canary sits between the buffer and the saved RBP/return address, and its lowest byte is `0x00`.
- Plain overflow ends in `*** stack smashing detected ***` and SIGABRT, never reaching EIP/RIP control.
- Lab bypass: overwrite exactly up to and including the canary's NUL byte so `printf` prints the remaining 7 canary bytes, then resend with the correct canary value in place. Real bugs rarely give this cleanly; the lesson is why leaks matter.
- Forking servers that reuse the same canary across children are the classic byte-by-byte brute force story (concept only).

## Level 4 - PIE plus ASLR (leak and base calculation)
Build: `gcc -O0 -fstack-protector-strong -pie -fPIE -o l4 l4.c`, ASLR on.
Source: the program prints the address of one of its own functions or a libc function once (deliberate lab leak), then has the overflow.
Teach: compute `base = leaked - offset_of_symbol_in_binary`, then `target = base + offset`. With pwntools set `elf.address = base` and `libc.address = libc_base`, then use `elf.sym[...]` as usual. The skill does not go beyond this lab leak.

## Level 5 - hardware and compiler hardening (conceptual plus checks)
No bypass work. Have the user inspect and understand:
- CET shadow stack and IBT: how `ret` compares against a protected shadow copy, why return address overwrite faults, and how to check support (`readelf -n`, `/proc/cpuinfo` flags `shstk`, `ibt`, kernel and glibc support level).
- ARM PAC/BTI and MTE (concept), Full RELRO (read-only GOT), `_FORTIFY_SOURCE` (`-D_FORTIFY_SOURCE=2` or `3`, `-O2` required), stack clash protection, hardened allocators.
- Why exploitation focus has moved to logic bugs, UAF and type confusion.
Defender view: show the compile line that turns everything on and fixes the lab programs: `gcc -O2 -D_FORTIFY_SOURCE=3 -fstack-protector-strong -fstack-clash-protection -fcf-protection=full -fPIE -pie -Wl,-z,relro,-z,now -Wl,-z,noexecstack`, and replace `read` with a bounded read into a correctly sized buffer.

## Debrief questions after each level
1. Which register or memory did you control, and how did you prove it?
2. Which mitigation was added, what exactly did it block?
3. What extra primitive (leak, gadget, write) was needed, and why?
4. How would you fix the source and the build flags?

## Notes
- glibc, kernel and toolchain changes (for example newer glibc removing some classic targets such as `__malloc_hook`) mean heap and libc tricks from older write-ups may not work. Check versions before promising a result.
- Prefer `pwndbg` or `GEF` over PEDA in 2026; the PEDA `pattern` commands used in the old skill do not handle 64-bit RIP faults the same way.
- This skill is untested on the user's VM; run each level once and correct commands where the output differs.
