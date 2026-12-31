#include "network.h"
#include <assert.h>
#include <sys/socket.h>
#include <sys/un.h>
typedef int Channel;
#include "agent_peer.h"

atomic_uint bm_classifier_pid;

int main(int argc, char **argv) {
    assert(argc == 3);
    assert(codex_server(argv[1], "/opt/homebrew/bin/codex"));
    assert(!codex_server(argv[1], "/opt/homebrew/bin/claude"));
    assert(!codex_server(argv[2], "/opt/homebrew/bin/codex"));
    assert(!launched_by(getpid(), "/unregistered"));
}
