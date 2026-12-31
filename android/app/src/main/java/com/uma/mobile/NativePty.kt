package com.uma.mobile

internal object NativePty {
    init {
        System.loadLibrary("uma_pty")
    }

    external fun nativeSpawn(workingDirectory: String, rows: Int, columns: Int): LongArray
    external fun nativeRead(fd: Int, buffer: ByteArray): Int
    external fun nativeWrite(fd: Int, buffer: ByteArray): Int
    external fun nativeResize(fd: Int, rows: Int, columns: Int): Int
    external fun nativeClose(fd: Int, pid: Int)
}
