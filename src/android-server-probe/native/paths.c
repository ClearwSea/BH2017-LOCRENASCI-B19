/* Linux ARM/i386 bridge, no libc/NDK dependency. JNI slots follow jni.h. */
typedef const char *(*get_utf)(void *, void *, unsigned char *);
typedef void (*release_utf)(void *, void *, const char *);
__attribute__((visibility("default")))
int Java_local_bh3_server19probe_NativePaths_changeDirectory(void *env, void *cls, void *path) {
    void **table = *(void ***)env;
    const char *text = ((get_utf)table[169])(env, path, 0);
    if (!text) return -12;
#if defined(__arm__)
    register long arg __asm__("r0") = (long)text;
    register long call __asm__("r7") = 12; /* Linux ARM __NR_chdir */
    __asm__ volatile("svc 0" : "+r"(arg) : "r"(call) : "memory", "cc");
    long result = arg;
#elif defined(__i386__)
    long result;
    /* Preserve EBX (the PIC GOT register) across the Linux i386 syscall. */
    __asm__ volatile("pushl %%ebx; movl %%ecx, %%ebx; int $0x80; popl %%ebx"
                     : "=a"(result) : "0"(12), "c"(text) : "memory", "cc");
#else
#error Unsupported native path bridge ABI
#endif
    ((release_utf)table[170])(env, path, text);
    return (int)result;
}
