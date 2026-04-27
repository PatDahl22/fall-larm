# Top-level ESP-IDF-projektfil. PlatformIO/IDF använder den här som entry
# point och letar sedan upp components/ + src/ (där vi lagt vår "main"-komponent).

cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(fallarm_edge)
