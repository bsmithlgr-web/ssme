#import "MirrorDisplay.h"
#import <dlfcn.h>

@interface CGVirtualDisplayMode : NSObject
- (instancetype)initWithWidth:(NSUInteger)width height:(NSUInteger)height refreshRate:(double)rate;
@end

@interface CGVirtualDisplaySettings : NSObject
@property(nonatomic) uint32_t hiDPI;
@property(nonatomic, retain) NSArray *modes;
@end

@interface CGVirtualDisplayDescriptor : NSObject
@property(nonatomic, retain) dispatch_queue_t queue;
@property(nonatomic, retain) NSString *name;
@property(nonatomic) uint32_t maxPixelsWide, maxPixelsHigh, serialNum, productID, vendorID;
@property(nonatomic) CGSize sizeInMillimeters;
@end

@interface CGVirtualDisplay : NSObject
- (instancetype)initWithDescriptor:(CGVirtualDisplayDescriptor *)descriptor;
- (BOOL)applySettings:(CGVirtualDisplaySettings *)settings;
@property(nonatomic, readonly) CGDirectDisplayID displayID;
@end

id MirrorDisplayMake(NSString *name, uint32_t width, uint32_t height, CGDirectDisplayID *display) {
    Class describe = NSClassFromString(@"CGVirtualDisplayDescriptor"), make = NSClassFromString(@"CGVirtualDisplay");
    Class set = NSClassFromString(@"CGVirtualDisplaySettings"), mode = NSClassFromString(@"CGVirtualDisplayMode");
    if (!describe || !make || !set || !mode) return nil;
    @try {
        CGVirtualDisplayDescriptor *wanted = [describe new];
        wanted.queue = dispatch_get_main_queue();
        wanted.name = name;
        wanted.maxPixelsWide = width;
        wanted.maxPixelsHigh = height;
        wanted.sizeInMillimeters = CGSizeMake(width * 0.23, height * 0.23);
        wanted.vendorID = 0x4D45;
        wanted.productID = 0x5353;
        wanted.serialNum = 1;
        CGVirtualDisplay *made = [[make alloc] initWithDescriptor:wanted];
        CGVirtualDisplaySettings *settings = [set new];
        settings.hiDPI = 0;
        settings.modes = @[ [[mode alloc] initWithWidth:width height:height refreshRate:30] ];
        if (!made || ![made applySettings:settings]) return nil;
        *display = made.displayID;
        return made;
    } @catch (NSException *trouble) {
        return nil;
    }
}

bool MirrorPlace(CGEventRef event, CGWindowID window, CGPoint inside) {
    static void (*place)(CGEventRef, CGPoint);
    static dispatch_once_t once;
    dispatch_once(&once, ^{ place = dlsym(RTLD_DEFAULT, "CGEventSetWindowLocation"); });
    if (!place) return false;
    CGEventSetIntegerValueField(event, (CGEventField)51, window);
    place(event, inside);
    return true;
}

bool MirrorAwake(pid_t pid, CGWindowID window, bool awake) {
    static CGError (*tell)(ProcessSerialNumber *, uint8_t *);
    static OSStatus (*find)(pid_t, ProcessSerialNumber *);
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        void *sky = dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight", RTLD_LAZY);
        tell = sky ? dlsym(sky, "SLPSPostEventRecordTo") : NULL;
        find = dlsym(RTLD_DEFAULT, "GetProcessForPID");
    });
    ProcessSerialNumber target = {0, 0};
    if (!tell || !find || find(pid, &target) != noErr) return false;
    uint8_t record[0xf8] = {0};
    record[0x04] = 0xf8;
    record[0x08] = 0x0d;
    record[0x8a] = awake ? 0x01 : 0x02;
    memcpy(record + 0x3c, &window, sizeof(window));
    return tell(&target, record) == kCGErrorSuccess;
}

CGWindowID MirrorWindowOf(AXUIElementRef element) {
    static AXError (*read)(AXUIElementRef, CGWindowID *);
    static dispatch_once_t once;
    dispatch_once(&once, ^{ read = dlsym(RTLD_DEFAULT, "_AXUIElementGetWindow"); });
    CGWindowID window = 0;
    return read && read(element, &window) == kAXErrorSuccess ? window : 0;
}
