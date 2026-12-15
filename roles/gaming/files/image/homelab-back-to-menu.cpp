// homelab-back-to-menu (gaming role, ADR-0012; 2026-12-15).
//
// Hold Back and Start together (a Switch controller's - and +) for 1.5 s on any
// controller streamed in, and the running game closes: the games menu comes back.
// It works the same in every emulator and also gets out of a game that hangs.
// Not while LB or RB is held too: Menu + View + LB + RB is Moonlight's own
// "leave the stream", which must not close the game.
//
// It reads only the input devices this container may open (the udev rule gives
// it Sunshine's virtual pads alone) that have both a Back and a Start button.
// To close a game it asks politely (SIGTERM) every program in GAMES below that
// runs in this container, then forces (SIGKILL) whatever is left after 4 s.
// --self-test checks the timing rules and exits 0 when they hold.
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <dirent.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <unistd.h>

static const char* const GAMES[] = {"dolphin-emu", "retroarch",   "pcsx2-qt", "melonDS",
                                    "PPSSPPSDL",   "mupen64plus", "zenity",   nullptr};
static const double HOLD_SECONDS = 1.5;
static const int MAX_PADS = 8;
static const int PATH_LEN = 300;  // "/proc/" or "/dev/input/" + any file name (255)

struct Pad
{
  int fd;
  char path[PATH_LEN];
  bool back, start, lb, rb;
};

// The rule, kept apart from the devices so the self-test can drive it.
struct Hold
{
  double since;  // when both became held; < 0 while not both held
  bool fired;    // closed once for this hold; reset on release
};

static bool any_both(const Pad* pads, int n)
{
  for (int i = 0; i < n; ++i)
    if (pads[i].back && pads[i].start && !pads[i].lb && !pads[i].rb)
      return true;
  return false;
}

// Returns true exactly once per hold, when it has lasted HOLD_SECONDS.
static bool hold_update(Hold* h, bool both, double now)
{
  if (!both)
  {
    h->since = -1;
    h->fired = false;
    return false;
  }
  if (h->since < 0)
    h->since = now;
  if (!h->fired && now - h->since >= HOLD_SECONDS)
  {
    h->fired = true;
    return true;
  }
  return false;
}

static double monotonic()
{
  timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec / 1e9;
}

static bool is_game(const char* comm)
{
  for (int i = 0; GAMES[i]; ++i)
    if (strcmp(comm, GAMES[i]) == 0)
      return true;
  return false;
}

// Sends sig (0: only count) to every game program; returns how many there are.
static int signal_games(int sig)
{
  DIR* d = opendir("/proc");
  if (!d)
    return 0;
  int n = 0;
  while (dirent* e = readdir(d))
  {
    if (e->d_name[0] < '0' || e->d_name[0] > '9')
      continue;
    char path[PATH_LEN], comm[32] = "";
    snprintf(path, sizeof path, "/proc/%s/comm", e->d_name);
    FILE* f = fopen(path, "r");
    if (!f)
      continue;
    if (fgets(comm, sizeof comm, f))
    {
      comm[strcspn(comm, "\n")] = 0;
      if (is_game(comm))
      {
        if (sig)
          kill(atoi(e->d_name), sig);
        ++n;
      }
    }
    fclose(f);
  }
  closedir(d);
  return n;
}

static void close_games()
{
  if (!signal_games(SIGTERM))
    return;
  fprintf(stderr, "homelab-back-to-menu: closing the game\n");
  for (int i = 0; i < 40 && signal_games(0); ++i)
    usleep(100000);
  if (signal_games(SIGKILL))
    fprintf(stderr, "homelab-back-to-menu: the game did not close; forced\n");
}

static bool has_key(int fd, int code)
{
  unsigned char bits[KEY_MAX / 8 + 1] = {};
  if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof bits), bits) < 0)
    return false;
  return bits[code / 8] & (1 << (code % 8));
}

// Opens every device not yet open that this container may read and that has
// Back and Start. Devices it may not open are skipped (the host's own).
static void rescan(Pad* pads, int* n)
{
  DIR* d = opendir("/dev/input");
  if (!d)
    return;
  while (dirent* e = readdir(d))
  {
    if (strncmp(e->d_name, "event", 5) != 0 || *n >= MAX_PADS)
      continue;
    char path[PATH_LEN];
    snprintf(path, sizeof path, "/dev/input/%s", e->d_name);
    bool open_already = false;
    for (int i = 0; i < *n; ++i)
      open_already |= strcmp(pads[i].path, path) == 0;
    if (open_already)
      continue;
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
      continue;
    if (!has_key(fd, BTN_SELECT) || !has_key(fd, BTN_START))
    {
      close(fd);
      continue;
    }
    Pad* p = &pads[(*n)++];
    p->fd = fd;
    snprintf(p->path, sizeof p->path, "%s", path);
    p->back = p->start = p->lb = p->rb = false;
  }
  closedir(d);
}

static int self_test()
{
  int failures = 0;
  auto expect = [&](bool got, bool want, const char* what) {
    if (got != want)
    {
      fprintf(stderr, "self-test FAILED: %s\n", what);
      ++failures;
    }
  };
  Pad pads[2] = {{-1, "a", false, false, false, false}, {-1, "b", false, false, false, false}};
  Hold h = {-1, false};
  expect(hold_update(&h, any_both(pads, 2), 0.0), false, "nothing held");
  pads[0].back = true;
  expect(hold_update(&h, any_both(pads, 2), 0.1), false, "Back alone");
  pads[0].start = true;
  expect(hold_update(&h, any_both(pads, 2), 0.2), false, "both just pressed");
  expect(hold_update(&h, any_both(pads, 2), 1.6), false, "held 1.4 s");
  expect(hold_update(&h, any_both(pads, 2), 1.7), true, "held 1.5 s");
  expect(hold_update(&h, any_both(pads, 2), 9.0), false, "still held: once only");
  pads[0].start = false;
  expect(hold_update(&h, any_both(pads, 2), 9.1), false, "released");
  pads[0].start = true;
  expect(hold_update(&h, any_both(pads, 2), 9.2), false, "pressed again");
  pads[0].back = false;
  expect(hold_update(&h, any_both(pads, 2), 9.5), false, "let go early");
  pads[0].back = true;
  expect(hold_update(&h, any_both(pads, 2), 10.0), false, "held again");
  expect(hold_update(&h, any_both(pads, 2), 11.6), true, "a new hold closes again");
  pads[0] = {-1, "a", true, false, false, false};
  pads[1] = {-1, "b", false, true, false, false};
  h = {-1, false};
  hold_update(&h, any_both(pads, 2), 0.0);
  expect(hold_update(&h, any_both(pads, 2), 5.0), false, "Back on one pad, Start on another");
  pads[0] = {-1, "a", true, true, true, true};
  h = {-1, false};
  hold_update(&h, any_both(pads, 2), 0.0);
  expect(hold_update(&h, any_both(pads, 2), 5.0), false, "Moonlight's leave combo (LB and RB too)");
  pads[0].lb = false;
  expect(hold_update(&h, any_both(pads, 2), 5.1), false, "RB still held");
  expect(is_game("dolphin-emu") && is_game("mupen64plus") && !is_game("es-de") && !is_game("sunshine"),
         true, "only games are closed");
  if (!failures)
    printf("homelab-back-to-menu self-test: ALL PASS\n");
  return failures ? 1 : 0;
}

int main(int argc, char** argv)
{
  if (argc > 1 && strcmp(argv[1], "--self-test") == 0)
    return self_test();

  Pad pads[MAX_PADS];
  int n = 0;
  Hold h = {-1, false};
  double next_scan = 0;
  for (;;)
  {
    double now = monotonic();
    if (now >= next_scan)
    {
      rescan(pads, &n);
      next_scan = now + 2;
    }
    if (n <= 0)
    {
      sleep(2);
      continue;
    }
    const int watched = n < MAX_PADS ? n : MAX_PADS;
    pollfd fds[MAX_PADS];
    for (int i = 0; i < watched; ++i)
      fds[i] = {pads[i].fd, POLLIN, 0};
    poll(fds, static_cast<nfds_t>(watched), 250);
    for (int i = 0; i < n; ++i)
    {
      input_event ev[64];
      ssize_t got = read(pads[i].fd, ev, sizeof ev);
      if (got < 0 && errno != EAGAIN)
      {
        // The controller went away (the stream ended): forget it.
        close(pads[i].fd);
        pads[i] = pads[--n];
        --i;
        continue;
      }
      for (ssize_t k = 0; got > 0 && k < got / (ssize_t)sizeof(input_event); ++k)
      {
        if (ev[k].type != EV_KEY)
          continue;
        if (ev[k].code == BTN_SELECT)
          pads[i].back = ev[k].value != 0;
        if (ev[k].code == BTN_START)
          pads[i].start = ev[k].value != 0;
        if (ev[k].code == BTN_TL)
          pads[i].lb = ev[k].value != 0;
        if (ev[k].code == BTN_TR)
          pads[i].rb = ev[k].value != 0;
      }
    }
    if (hold_update(&h, any_both(pads, n), monotonic()))
      close_games();
  }
}
