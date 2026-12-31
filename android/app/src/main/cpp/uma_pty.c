#define _GNU_SOURCE
#include <jni.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static void throw_io(JNIEnv *env, const char *message) {
    jclass cls = (*env)->FindClass(env, "java/io/IOException");
    if (cls != NULL) (*env)->ThrowNew(env, cls, message);
}

JNIEXPORT jlongArray JNICALL
Java_com_uma_mobile_NativePty_nativeSpawn(JNIEnv *env, jobject thiz,
                                          jstring cwd_value, jint rows, jint cols) {
    (void)thiz;
    const char *cwd = (*env)->GetStringUTFChars(env, cwd_value, NULL);
    if (cwd == NULL) return NULL;

    int master = posix_openpt(O_RDWR | O_NOCTTY | O_CLOEXEC);
    if (master < 0 || grantpt(master) != 0 || unlockpt(master) != 0) {
        if (master >= 0) close(master);
        (*env)->ReleaseStringUTFChars(env, cwd_value, cwd);
        throw_io(env, "No se pudo crear el pseudo-terminal Android");
        return NULL;
    }

    char slave_name[128];
    if (ptsname_r(master, slave_name, sizeof(slave_name)) != 0) {
        close(master);
        (*env)->ReleaseStringUTFChars(env, cwd_value, cwd);
        throw_io(env, "No se pudo resolver el dispositivo PTY");
        return NULL;
    }

    struct winsize window = {0};
    window.ws_row = (unsigned short)(rows < 5 ? 5 : (rows > 100 ? 100 : rows));
    window.ws_col = (unsigned short)(cols < 20 ? 20 : (cols > 240 ? 240 : cols));
    ioctl(master, TIOCSWINSZ, &window);

    pid_t child = fork();
    if (child < 0) {
        close(master);
        (*env)->ReleaseStringUTFChars(env, cwd_value, cwd);
        throw_io(env, "No se pudo iniciar el proceso de shell");
        return NULL;
    }

    if (child == 0) {
        close(master);
        if (setsid() < 0) _exit(126);
        int slave = open(slave_name, O_RDWR);
        if (slave < 0) _exit(126);
        ioctl(slave, TIOCSCTTY, 0);
        dup2(slave, STDIN_FILENO);
        dup2(slave, STDOUT_FILENO);
        dup2(slave, STDERR_FILENO);
        if (slave > STDERR_FILENO) close(slave);
        if (chdir(cwd) != 0) chdir("/");
        setenv("HOME", cwd, 1);
        setenv("TMPDIR", "/data/local/tmp", 0);
        setenv("PATH", "/system/bin:/system/xbin", 1);
        setenv("TERM", "xterm-256color", 1);
        setenv("COLORTERM", "truecolor", 1);
        execl("/system/bin/sh", "sh", "-i", (char *)NULL);
        _exit(127);
    }

    (*env)->ReleaseStringUTFChars(env, cwd_value, cwd);
    int flags = fcntl(master, F_GETFL, 0);
    if (flags >= 0) fcntl(master, F_SETFL, flags | O_NONBLOCK);

    jlong values[2] = {(jlong)master, (jlong)child};
    jlongArray result = (*env)->NewLongArray(env, 2);
    if (result == NULL) {
        kill(-child, SIGKILL);
        close(master);
        return NULL;
    }
    (*env)->SetLongArrayRegion(env, result, 0, 2, values);
    return result;
}

JNIEXPORT jint JNICALL
Java_com_uma_mobile_NativePty_nativeRead(JNIEnv *env, jobject thiz,
                                         jint fd, jbyteArray target) {
    (void)thiz;
    jsize length = (*env)->GetArrayLength(env, target);
    if (length <= 0) return 0;
    jbyte *bytes = (*env)->GetByteArrayElements(env, target, NULL);
    if (bytes == NULL) return -1;
    ssize_t count = read(fd, bytes, (size_t)length);
    int saved_errno = errno;
    (*env)->ReleaseByteArrayElements(env, target, bytes, count > 0 ? 0 : JNI_ABORT);
    if (count >= 0) return (jint)count;
    if (saved_errno == EAGAIN || saved_errno == EWOULDBLOCK || saved_errno == EINTR) return 0;
    if (saved_errno == EIO) return -1;
    return -1;
}

JNIEXPORT jint JNICALL
Java_com_uma_mobile_NativePty_nativeWrite(JNIEnv *env, jobject thiz,
                                          jint fd, jbyteArray source) {
    (void)thiz;
    jsize length = (*env)->GetArrayLength(env, source);
    if (length <= 0) return 0;
    jbyte *bytes = (*env)->GetByteArrayElements(env, source, NULL);
    if (bytes == NULL) return -1;
    ssize_t count = write(fd, bytes, (size_t)length);
    int saved_errno = errno;
    (*env)->ReleaseByteArrayElements(env, source, bytes, JNI_ABORT);
    if (count >= 0) return (jint)count;
    if (saved_errno == EAGAIN || saved_errno == EWOULDBLOCK || saved_errno == EINTR) return 0;
    return -1;
}

JNIEXPORT jint JNICALL
Java_com_uma_mobile_NativePty_nativeResize(JNIEnv *env, jobject thiz,
                                           jint fd, jint rows, jint cols) {
    (void)env; (void)thiz;
    struct winsize window = {0};
    window.ws_row = (unsigned short)(rows < 5 ? 5 : (rows > 100 ? 100 : rows));
    window.ws_col = (unsigned short)(cols < 20 ? 20 : (cols > 240 ? 240 : cols));
    return ioctl(fd, TIOCSWINSZ, &window);
}

JNIEXPORT void JNICALL
Java_com_uma_mobile_NativePty_nativeClose(JNIEnv *env, jobject thiz,
                                          jint fd, jint pid) {
    (void)env; (void)thiz;
    if (pid > 0) {
        kill(-(pid_t)pid, SIGTERM);
        int status = 0;
        for (int attempt = 0; attempt < 10; ++attempt) {
            pid_t result = waitpid((pid_t)pid, &status, WNOHANG);
            if (result == (pid_t)pid || (result < 0 && errno == ECHILD)) break;
            struct timespec delay = {0, 50 * 1000 * 1000};
            nanosleep(&delay, NULL);
        }
        if (waitpid((pid_t)pid, &status, WNOHANG) == 0) {
            kill(-(pid_t)pid, SIGKILL);
            waitpid((pid_t)pid, &status, 0);
        }
    }
    if (fd >= 0) close(fd);
}
