cmake_minimum_required(VERSION 3.15)
project(OpenDALI VERSION 0.1.0 LANGUAGES C)
add_library(opendali c/src/dali.c c/src/bus.c)
target_include_directories(opendali PUBLIC
  $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/c/src>
  $<INSTALL_INTERFACE:include>)
target_compile_features(opendali PUBLIC c_std_99)
install(TARGETS opendali EXPORT OpenDALITargets)
install(FILES LICENSE DESTINATION share/licenses/OpenDALI)
install(FILES c/src/dali.h c/src/OpenDALI.h DESTINATION include)
install(EXPORT OpenDALITargets NAMESPACE OpenDALI:: DESTINATION lib/cmake/OpenDALI
  FILE OpenDALIConfig.cmake)

include(CTest)
if(BUILD_TESTING)
  enable_language(CXX)
  add_executable(wire_test tests/wire.c)
  target_link_libraries(wire_test PRIVATE opendali)
  add_test(NAME wire COMMAND wire_test ${CMAKE_CURRENT_SOURCE_DIR}/tests/vectors.txt)
  add_executable(cpp_test tests/controller.cpp)
  target_compile_features(cpp_test PRIVATE cxx_std_11)
  target_link_libraries(cpp_test PRIVATE opendali)
  add_test(NAME cpp COMMAND cpp_test)
endif()
