#import <ApplicationServices/ApplicationServices.h>
#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

id _Nullable MirrorDisplayMake(NSString *name, uint32_t width, uint32_t height, CGDirectDisplayID *display);
bool MirrorPlace(CGEventRef event, CGWindowID window, CGPoint inside);
CGWindowID MirrorWindowOf(AXUIElementRef element);
bool MirrorAwake(pid_t pid, CGWindowID window, bool awake);

NS_ASSUME_NONNULL_END
