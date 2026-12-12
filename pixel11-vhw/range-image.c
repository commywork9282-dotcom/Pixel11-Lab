#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

static ssize_t (*original_pread)(int, void *, size_t, off64_t);
static int connection = -1;
static struct stat image;
static int image_available;

static int transfer(int fd, void *buffer, size_t size, int sending) {
    unsigned char *cursor = buffer;
    while (size > 0) {
        ssize_t count = sending ? send(fd, cursor, size, MSG_NOSIGNAL) : read(fd, cursor, size);
        if (count < 0 && errno == EINTR)
            continue;
        if (count <= 0)
            return -1;
        cursor += count;
        size -= count;
    }
    return 0;
}

ssize_t pread64(int fd, void *buffer, size_t size, off64_t offset) {
    if (!original_pread) {
        original_pread = dlsym(RTLD_NEXT, "pread64");
        const char *image_path = getenv("PIXEL_RANGE_IMAGE");
        image_available = image_path && stat(image_path, &image) == 0;
    }
    struct stat current;
    if (!image_available || fstat(fd, &current) || current.st_dev != image.st_dev ||
        current.st_ino != image.st_ino)
        return original_pread(fd, buffer, size, offset);
    if (offset < 0) {
        errno = EINVAL;
        return -1;
    }
    if (offset >= image.st_size)
        return 0;
    if (size > (uint64_t)(image.st_size - offset))
        size = image.st_size - offset;
    if (connection < 0) {
        const char *socket_path = getenv("PIXEL_RANGE_SOCKET");
        struct sockaddr_un address = {.sun_family = AF_UNIX};
        if (!socket_path || strlen(socket_path) >= sizeof(address.sun_path)) {
            errno = EINVAL;
            return -1;
        }
        memcpy(address.sun_path, socket_path, strlen(socket_path) + 1);
        int socket_fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
        if (socket_fd < 0)
            return -1;
        if (connect(socket_fd, (struct sockaddr *)&address, sizeof(address))) {
            close(socket_fd);
            return -1;
        }
        connection = socket_fd;
    }
    uint64_t request[2] = {offset, size};
    if (transfer(connection, request, sizeof(request), 1) || transfer(connection, buffer, size, 0)) {
        errno = EIO;
        return -1;
    }
    return size;
}
