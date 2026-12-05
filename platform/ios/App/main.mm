#import <UIKit/UIKit.h>

// The mcpp core owns its C++ runtime. Keep this header-free boundary free of
// standard-library types so the UIKit shell can use Xcode's SDK toolchain.
namespace huxerui {
int RunApplication();
}

int main() {
  @autoreleasepool {
    return huxerui::RunApplication();
  }
}
