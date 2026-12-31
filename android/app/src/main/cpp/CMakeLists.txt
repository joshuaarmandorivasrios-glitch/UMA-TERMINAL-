cmake_minimum_required(VERSION 3.22.1)
project(uma_pty C)

add_library(uma_pty SHARED uma_pty.c)
target_compile_features(uma_pty PRIVATE c_std_11)
target_compile_options(uma_pty PRIVATE -Wall -Wextra -Werror)
target_link_libraries(uma_pty log)
