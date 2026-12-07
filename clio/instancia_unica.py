# componente: instancia-unica v1 (fonte: Project-GAIA/componentes/instancia_unica.py; atualizar com scripts/componentes.py)
"""Um processo do projeto por vez, por mutex nomeado do Windows.

O mutex existe enquanto o processo vive e o Windows o solta sozinho quando o
processo morre, até numa queda: não há arquivo de trava para limpar, PID
reaproveitado depois de reiniciar nem porta ocupada à toa. Também não depende
do servidor do projeto responder (a checagem por `GET /api/saude` falhava com
o servidor ocupado ou subindo, e abria uma segunda janela; CLIO 0.48.0).

    if not instancia_unica.reservar("Clio"):
        janela_web.focar_existente("Clio", espera_s=60)   # ou só sair
        return

- `reservar(nome)`: True se este é o único processo com esse nome (e o
  reserva até o fim do processo).
- `ja_aberto(nome)`: outro processo reservou, sem reservar nada (ex.: um
  modo de linha de comando que pede ao processo aberto em vez de subir outro).

Quem precisa receber comando da segunda abertura (TENKO, IRIS) continua com
`QLocalServer` ou canal próprio; projeto com ponte HTTP já fica único pela
porta (`ponte-http`).

Componente do ecossistema (`Project-GAIA/docs/COMPONENTES.md`): cada projeto
leva uma cópia idêntica, sem pacote compartilhado. Mudança se faz na fonte e
se espalha com `scripts/componentes.py`.
"""

import ctypes
import ctypes.wintypes as wt

PREFIXO = "Local\\Nordware."   # Local\: vale para a sessão do usuário
_JA_EXISTE = 183               # ERROR_ALREADY_EXISTS
_SINCRONIZAR = 0x00100000      # SYNCHRONIZE: abrir só para ver se existe

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.restype = wt.HANDLE
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
_kernel32.OpenMutexW.restype = wt.HANDLE
_kernel32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
_kernel32.CloseHandle.argtypes = [wt.HANDLE]

_reservados: dict[str, int] = {}   # nome -> handle; fica aberto até o processo acabar


def _nome_completo(nome: str) -> str:
    return nome if "\\" in nome else PREFIXO + nome


def reservar(nome: str) -> bool:
    """True se nenhum outro processo reservou `nome`; a reserva vale até o
    processo acabar. Chamar de novo no mesmo processo continua True."""
    if nome in _reservados:
        return True
    handle = _kernel32.CreateMutexW(None, False, _nome_completo(nome))
    if not handle:
        return False
    if ctypes.get_last_error() == _JA_EXISTE:
        _kernel32.CloseHandle(handle)
        return False
    _reservados[nome] = handle
    return True


def ja_aberto(nome: str) -> bool:
    """Algum processo (inclusive este) reservou `nome`."""
    handle = _kernel32.OpenMutexW(_SINCRONIZAR, False, _nome_completo(nome))
    if not handle:
        return False
    _kernel32.CloseHandle(handle)
    return True


def liberar(nome: str) -> None:
    """Solta a reserva antes do fim do processo (testes, troca de modo)."""
    handle = _reservados.pop(nome, None)
    if handle:
        _kernel32.CloseHandle(handle)
