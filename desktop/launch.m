// Native Mac window for the offline dashboard. The page can request a
// counts export or update. The user chooses the file in a native sheet.
#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#include <unistd.h>
#include <sys/socket.h>

static NSString *homeURL;
static BOOL canRecoverEngine;

// Video goes directly to native views. WebKit never receives a pixel.
@interface Monitor : NSView
@property NSNumber *slot, *run;
@property NSFileHandle *channel;
@property NSTextField *caption;
@property NSButton *expand;
@property NSButton *labelsButton;
@property BOOL labelsHidden;
@property NSImage *image;
@property NSArray<NSDictionary *> *badges;
@property NSPoint start;
@property BOOL dragging;
@property BOOL expanded;
@property NSTimeInterval updated;
@end

@implementation Monitor
- (BOOL)acceptsFirstResponder { return YES; }
- (BOOL)isFlipped { return YES; }
- (BOOL)acceptsFirstMouse:(NSEvent *)event { return YES; }
- (void)toggleLabels:(id)sender {
    self.labelsHidden=!self.labelsHidden;
    self.labelsButton.title=self.labelsHidden ? @"Show labels" : @"Hide labels";
    self.needsDisplay=YES;
    [self.window makeFirstResponder:self];
}
- (NSRect)picture {
    NSSize s=self.image.size, b=self.bounds.size;
    if (s.width<1 || s.height<1) return NSZeroRect;
    CGFloat scale=MIN(b.width/s.width,b.height/s.height);
    return NSMakeRect((b.width-scale*s.width)/2,(b.height-scale*s.height)/2,
                      s.width*scale,s.height*scale);
}
- (void)drawRect:(NSRect)dirty {
    [[NSColor colorWithRed:.05 green:.13 blue:.16 alpha:1] setFill];
    NSRectFill(self.bounds);
    NSRect video=self.picture;
    if (NSIsEmptyRect(video)) return;
    [self.image drawInRect:video fromRect:NSZeroRect operation:NSCompositingOperationCopy
                  fraction:1 respectFlipped:YES hints:nil];
    if (self.labelsHidden) return;
    // Use precisely the same aspect-fit transform for labels and hit testing.
    // Native type stays sharp at large window sizes, including Unicode names.
    CGFloat scale=video.size.width/self.image.size.width;
    [NSGraphicsContext saveGraphicsState];
    NSAffineTransform *transform=[NSAffineTransform transform];
    [transform translateXBy:video.origin.x yBy:video.origin.y];
    [transform scaleBy:scale];
    [transform concat];
    for (int pass=0;pass<2;pass++) {
        for (NSDictionary *data in self.badges) {
            NSArray *rgb=data[@"color"], *point=data[@"point"], *box=data[@"rect"];
            NSColor *color=[NSColor colorWithSRGBRed:[rgb[0] doubleValue]/255
                                               green:[rgb[1] doubleValue]/255
                                                blue:[rgb[2] doubleValue]/255 alpha:1];
            CGFloat x=[box[0] doubleValue], y=[box[1] doubleValue];
            CGFloat w=[box[2] doubleValue], h=[box[3] doubleValue];
            if (!pass) {
                NSPoint p=NSMakePoint([point[0] doubleValue],[point[1] doubleValue]);
                NSPoint tip=NSMakePoint(MIN(x+w-7,MAX(x+7,p.x)),MIN(y+h-4,MAX(y+4,p.y)));
                [color set];
                NSBezierPath *lead=[NSBezierPath bezierPath];
                lead.lineWidth=2;
                [lead moveToPoint:p];
                [lead lineToPoint:tip];
                [lead stroke];
                [[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(p.x-3,p.y-3,6,6)] fill];
                continue;
            }
            NSBezierPath *card=[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(x,y,w,h) xRadius:8 yRadius:8];
            [[NSColor colorWithSRGBRed:.032 green:.088 blue:.114 alpha:.93] setFill];
            [card fill];
            [[color colorWithAlphaComponent:.84] setStroke];
            card.lineWidth=1.25;
            [card stroke];
            NSString *name=data[@"name"];
            NSString *counts=[NSString stringWithFormat:@"In %@   /   Out %@",data[@"entered"],data[@"left"]];
            for (int i=0;i<2;i++) {
                NSString *text=i ? counts : name;
                NSFont *font=i ? [NSFont monospacedDigitSystemFontOfSize:18 weight:NSFontWeightSemibold] :
                                 [NSFont systemFontOfSize:19 weight:NSFontWeightBold];
                CGFloat width=[text sizeWithAttributes:@{NSFontAttributeName:font}].width;
                if (width>w-18) font=[NSFont fontWithDescriptor:font.fontDescriptor size:font.pointSize*(w-18)/width];
                NSDictionary *attrs=@{NSFontAttributeName:font,NSForegroundColorAttributeName:i?NSColor.whiteColor:color};
                CGFloat mid=y+(i?40:16);
                [text drawAtPoint:NSMakePoint(x+10,mid-[text sizeWithAttributes:attrs].height/2) withAttributes:attrs];
            }
        }
    }
    [NSGraphicsContext restoreGraphicsState];
}
- (void)send:(NSArray *)values {
    NSMutableData *line = [[NSJSONSerialization dataWithJSONObject:values options:0 error:nil] mutableCopy];
    [line appendBytes:"\n" length:1];
    // Never block the application event loop if the worker has gone away.
    send(self.channel.fileDescriptor,line.bytes,line.length,MSG_DONTWAIT);
}
- (NSPoint)relativePoint:(NSEvent *)event {
    NSPoint p = [self convertPoint:event.locationInWindow fromView:nil];
    NSRect r=self.picture;
    if (NSIsEmptyRect(r)) return NSMakePoint(-1,-1);
    return NSMakePoint((p.x-r.origin.x)/r.size.width,(p.y-r.origin.y)/r.size.height);
}
- (void)mouseDown:(NSEvent *)event {
    [self.window makeFirstResponder:self];
    NSPoint p=[self relativePoint:event];
    self.dragging = p.x>=0 && p.x<=1 && p.y>=0 && p.y<=1;
    self.start=p;
}
- (void)mouseUp:(NSEvent *)event {
    if (!self.dragging || !self.image) return;
    self.dragging=NO;
    NSPoint p=[self relativePoint:event];
    [self send:@[self.slot,self.run,@"mouse",@(self.start.x),@(self.start.y),
                 @(MIN(1,MAX(0,p.x))),@(MIN(1,MAX(0,p.y)))]];
}
- (void)keyDown:(NSEvent *)event {
    NSString *chars=event.charactersIgnoringModifiers.lowercaseString;
    if ([chars isEqualToString:@"l"]) {
        [self toggleLabels:nil];
        return;
    }
    if ([chars isEqualToString:@"\033"] && self.expanded) {
        [self.expand performClick:nil];
        return;
    }
    if (chars.length==1 && [@"pncr\r\b\177\033" containsString:chars])
        [self send:@[self.slot,self.run,@"key",@([chars characterAtIndex:0])]];
    else [super keyDown:event];
}
@end

static BOOL receiveBytes(int fd, void *target, size_t count) {
    while (count) {
        ssize_t n=recv(fd,target,count,0);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return NO;
        count-=n;
        target=(char *)target+n;
    }
    return YES;
}

@interface CounterApp : NSObject <NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandlerWithReply>
@property NSWindow *window;
@property WKWebView *page;
@property NSTextField *message;
@property NSTask *engine;
@property NSTask *releaseCheck;
@property NSFileHandle *channel;
@property NSMutableDictionary<NSNumber *, Monitor *> *monitors;
@property NSNumber *expanded;
@property BOOL closing;
@property BOOL installing;
@property BOOL ready;
@property BOOL loaded;
@end

@implementation CounterApp
- (void)togglePreview:(NSButton *)sender {
    for (Monitor *tile in self.monitors.allValues) {
        if (tile.expand!=sender) continue;
        self.expanded=self.expanded ? nil : tile.slot;
        [self layoutMonitors];
        [self.window makeFirstResponder:tile];
        break;
    }
}
- (void)layoutMonitors {
    NSSize s=self.window.contentView.bounds.size;
    NSArray *keys=self.expanded ? @[self.expanded] : [self.monitors.allKeys sortedArrayUsingSelector:@selector(compare:)];
    for (Monitor *tile in self.monitors.allValues) {
        BOOL hide=self.expanded && ![tile.slot isEqual:self.expanded];
        tile.hidden=tile.caption.hidden=tile.expand.hidden=tile.labelsButton.hidden=hide;
        tile.expand.title=self.expanded ? @"Show controls" : @"Expand";
        tile.expanded=self.expanded!=nil;
    }
    CGFloat height=0;
    if (keys.count) {
        NSUInteger columns=MIN(keys.count,2u);
        NSUInteger rows=(keys.count+columns-1)/columns;
        CGFloat width=s.width/columns;
        CGFloat ratio=9.0/16;
        for (NSNumber *key in keys) {
            NSSize pixels=self.monitors[key].image.size;
            if (pixels.width>0) ratio=MAX(ratio,pixels.height/pixels.width);
        }
        height=self.expanded ? s.height : MIN(MIN(s.height*.67,s.height-206),(width*ratio+32)*rows);
        CGFloat h=height/rows;
        NSUInteger index=0;
        for (NSNumber *key in keys) {
            Monitor *tile=self.monitors[key];
            CGFloat x=(index%columns)*width,y=s.height-(index/columns+1)*h;
            CGFloat button=self.expanded ? 132 : (width<340 ? 76 : 94);
            tile.frame=NSMakeRect(x+1,y+1,width-2,MAX(1,h-32));
            tile.caption.frame=NSMakeRect(x+8,y+h-25,MAX(1,width-button-128),19);
            tile.expand.frame=NSMakeRect(x+width-button-5,y+h-30,button,29);
            tile.labelsButton.frame=NSMakeRect(x+width-button-117,y+h-30,110,29);
            tile.needsDisplay=YES;
            index++;
        }
    }
    if (self.loaded && self.engine.running) self.page.hidden=self.expanded!=nil;
    if (!self.expanded) self.page.frame=NSMakeRect(0,0,s.width,s.height-height);
}
- (void)windowDidResize:(NSNotification *)note { [self layoutMonitors]; }
- (void)displayFrame:(NSData *)bytes labels:(NSArray *)badges slot:(NSNumber *)slot run:(NSNumber *)run {
    if (self.closing) return;
    Monitor *tile=self.monitors[slot];
    if (!bytes.length) {
        if ([run isEqual:tile.run]) {
            [tile.caption removeFromSuperview];
            [tile.expand removeFromSuperview];
            [tile.labelsButton removeFromSuperview];
            if ([self.expanded isEqual:slot]) self.expanded=nil;
            [tile removeFromSuperview];
            [self.monitors removeObjectForKey:slot];
            [self layoutMonitors];
        }
        return;
    }
    BOOL newTile=!tile;
    if (newTile) {
        tile=[Monitor new];
        tile.slot=slot;
        tile.channel=self.channel;
        tile.wantsLayer=YES;
        tile.expand=[NSButton buttonWithTitle:@"Expand" target:self action:@selector(togglePreview:)];
        tile.labelsButton=[NSButton buttonWithTitle:@"Hide labels" target:tile action:@selector(toggleLabels:)];
        tile.labelsButton.toolTip=@"Toggle name and count labels. Counting continues.";
        tile.expand.toolTip=@"Expand this preview. Press Escape to return to the controls.";
        tile.caption=[NSTextField labelWithString:@""];
        tile.caption.lineBreakMode=NSLineBreakByTruncatingTail;
        tile.caption.font=[NSFont systemFontOfSize:13 weight:NSFontWeightMedium];
        self.monitors[slot]=tile;
        [self.window.contentView addSubview:tile];
        [self.window.contentView addSubview:tile.caption];
        [self.window.contentView addSubview:tile.expand];
        [self.window.contentView addSubview:tile.labelsButton];
    }
    if (![run isEqual:tile.run]) tile.dragging=NO;
    tile.run=run;
    tile.updated=NSProcessInfo.processInfo.systemUptime;
    tile.image=[[NSImage alloc] initWithData:bytes];
    tile.badges=badges;
    tile.needsDisplay=YES;
    if (newTile) [self layoutMonitors];
    tile.caption.stringValue=slot.intValue ? [NSString stringWithFormat:@"Camera %@   ·   Local preview",slot] :
        @"Local preview   ·   Click to follow    ·    N adds a spot    ·    P edits the primary area";
}
- (void)readFrames {
    int fd=self.channel.fileDescriptor;
    while (YES) {
        @autoreleasepool {
            uint32_t slot,length,metadata;
            uint64_t run;
            if (!receiveBytes(fd,&slot,4) || !receiveBytes(fd,&run,8) || !receiveBytes(fd,&length,4) ||
                !receiveBytes(fd,&metadata,4)) return;
            length=ntohl(length);
            metadata=ntohl(metadata);
            if (length>4000000 || metadata>65536) return;
            NSMutableData *labels=[NSMutableData dataWithLength:metadata];
            if (!receiveBytes(fd,labels.mutableBytes,metadata)) return;
            NSArray *items=metadata ? [NSJSONSerialization JSONObjectWithData:labels options:0 error:nil] : @[];
            if (![items isKindOfClass:NSArray.class] || items.count>12) return;
            NSMutableData *data=[NSMutableData dataWithLength:length];
            if (!receiveBytes(fd,data.mutableBytes,length)) return;
            dispatch_sync(dispatch_get_main_queue(), ^{
                [self displayFrame:data labels:items slot:@(ntohl(slot)) run:@(CFSwapInt64BigToHost(run))];
            });
        }
    }
}
- (void)displayError:(NSString *)text {
    fprintf(stderr, "People Counter: %s\n",text.UTF8String);
    self.page.hidden = YES;
    self.message.stringValue = text;
    self.message.hidden = NO;
}

- (void)applicationDidFinishLaunching:(NSNotification *)note {
    NSMenu *menu = [NSMenu new];
    NSMenuItem *main = [menu addItemWithTitle:@"People Counter" action:nil keyEquivalent:@""];
    main.submenu = [NSMenu new];
    [main.submenu addItemWithTitle:@"Quit People Counter" action:@selector(terminate:) keyEquivalent:@"q"];
    NSMenuItem *edit = [menu addItemWithTitle:@"Edit" action:nil keyEquivalent:@""];
    edit.submenu = [NSMenu new];
    [edit.submenu addItemWithTitle:@"Cut" action:@selector(cut:) keyEquivalent:@"x"];
    [edit.submenu addItemWithTitle:@"Copy" action:@selector(copy:) keyEquivalent:@"c"];
    [edit.submenu addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
    [edit.submenu addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
    NSApp.mainMenu = menu;
    NSRect screen = NSScreen.mainScreen.visibleFrame;
    NSRect frame = NSMakeRect(0,0,MIN(1280,screen.size.width-48),MIN(1000,screen.size.height-64));
    self.window = [[NSWindow alloc] initWithContentRect:frame
      styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskMiniaturizable|NSWindowStyleMaskResizable
      backing:NSBackingStoreBuffered defer:NO];
    self.window.releasedWhenClosed = NO;
    self.window.delegate = self;
    self.window.title = @"People Counter";
    self.window.contentMinSize = NSMakeSize(540,500);
    [self.window center];
    self.message = [NSTextField wrappingLabelWithString:@"Opening People Counter…"];
    self.message.font = [NSFont systemFontOfSize:17 weight:NSFontWeightMedium];
    self.message.alignment = NSTextAlignmentCenter;
    self.message.frame = NSMakeRect((frame.size.width-460)/2,frame.size.height/2-90,460,130);
    self.message.autoresizingMask = NSViewMinXMargin|NSViewMaxXMargin|NSViewMinYMargin|NSViewMaxYMargin;
    [self.window.contentView addSubview:self.message];
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activate];

    WKWebViewConfiguration *config = [WKWebViewConfiguration new];
    config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
    [config.userContentController addScriptMessageHandlerWithReply:self
        contentWorld:WKContentWorld.pageWorld name:@"saveCounts"];
    [config.userContentController addScriptMessageHandlerWithReply:self
        contentWorld:WKContentWorld.pageWorld name:@"staffReview"];
    if (![homeURL containsString:@":8767/"])
        [config.userContentController addScriptMessageHandlerWithReply:self
            contentWorld:WKContentWorld.pageWorld name:@"macUpdate"];
    self.page = [[WKWebView alloc] initWithFrame:frame configuration:config];
    self.page.navigationDelegate = self;
    self.page.UIDelegate = self;
    self.page.hidden = YES;
    [self.window.contentView addSubview:self.page];

    self.monitors = [NSMutableDictionary dictionary];
    [NSTimer scheduledTimerWithTimeInterval:0.5 repeats:YES block:^(NSTimer *timer){
        for (Monitor *tile in self.monitors.allValues) {
            if (NSProcessInfo.processInfo.systemUptime-tile.updated>2) {
                tile.image=nil;
                tile.badges=nil;
                tile.needsDisplay=YES;
                tile.caption.stringValue=@"Waiting for new frames…";
            }
        }
    }];
    int pair[2], yes=1;
    if (socketpair(AF_UNIX,SOCK_STREAM,0,pair)) {
        [self displayError:@"Could not create a private preview. Reopen the app."];
        return;
    }
    setsockopt(pair[0],SOL_SOCKET,SO_NOSIGPIPE,&yes,sizeof(yes));
    self.channel=[[NSFileHandle alloc] initWithFileDescriptor:pair[0] closeOnDealloc:YES];
    NSFileHandle *childEnd=[[NSFileHandle alloc] initWithFileDescriptor:pair[1] closeOnDealloc:YES];
    self.engine.standardInput = childEnd;
    NSPipe *output = [NSPipe pipe];
    self.engine.standardOutput = output;
    __weak CounterApp *owner = self;
    self.engine.terminationHandler = ^(NSTask *child) {
        dispatch_async(dispatch_get_main_queue(), ^{
            CounterApp *self = owner;
            if (self.installing) return;
            if (self.closing) {
                [NSApp replyToApplicationShouldTerminate:YES];
            } else if (child.terminationStatus == 0 && self.ready) {
                [NSApp terminate:nil];
            } else if (self.ready && canRecoverEngine && child.terminationStatus != 48 && child.terminationStatus != 49) {
                // Only a standard desktop launch may retry. Replace this process
                // after its child has exited. A second failure stays visible.
                canRecoverEngine=NO;
                const char *exe=NSBundle.mainBundle.executablePath.fileSystemRepresentation;
                execl(exe,exe,"--counter-retried",(char *)NULL);
                [self displayError:@"The counter could not restart. Reopen the app."];
            } else if (child.terminationStatus == 48) {
                [self displayError:@"The local port 8766 is busy. If the earlier People Counter page is open, choose Quit app there. Then close this window and open People Counter again."];
            } else {
                [self displayError:@"The local counter stopped. Close this window and reopen the complete People Counter app. Check that your account can save count history."];
            }
        });
    };
    NSError *error = nil;
    if (![self.engine launchAndReturnError:&error]) {
        [self displayError:@"Could not open the bundled counter. Extract the entire app from the ZIP and try again."];
        return;
    }
    [childEnd closeFile];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{ [self readFrames]; });
    // Load only after OUR child has successfully bound the loopback port.
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        NSFileHandle *pipe = output.fileHandleForReading;
        NSData *expected = [@"PC_READY\n" dataUsingEncoding:NSUTF8StringEncoding];
        if ([[pipe readDataOfLength:expected.length] isEqualToData:expected]) {
            dispatch_async(dispatch_get_main_queue(), ^{
                if (self.closing || !self.engine.running) return;
                self.ready = YES;
                NSString *start=[homeURL containsString:@":8767/"] ? homeURL : [homeURL stringByAppendingString:@"?mode=booths"];
                [self.page loadRequest:[NSURLRequest requestWithURL:[NSURL URLWithString:start]]];
            });
        }
        while (YES) {
            @autoreleasepool {
                if (!pipe.availableData.length) break;
            }
        }
    });
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 15*NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (!self.loaded && self.engine.running && !self.closing)
            [self displayError:@"The counter is taking longer than expected. If the dashboard does not appear, close this window and reopen the app."];
    });
}

- (BOOL)windowShouldClose:(NSWindow *)sender { return !self.installing; }

- (void)installArchive:(NSURL *)file checksum:(NSString *)digest origin:(NSString *)origin reply:(void (^)(id, NSString *))reply {
    NSNumber *local=nil;
    if (!file.isFileURL || ![file getResourceValue:&local forKey:NSURLVolumeIsLocalKey error:nil] || !local.boolValue) {
        reply(@{@"error":@"Select a ZIP on a local drive."},nil);
        return;
    }
    NSAlert *alert=[NSAlert new];
    alert.messageText=@"Install the Mac update and restart?";
    alert.informativeText=[NSString stringWithFormat:
        @"%@\n\nOnly install a trusted build. Verify this SHA-256 independently.\n\n%@\n\nThe current app stays beside the new one as a backup. Older unchanged backups created by this updater may be removed. Your history stays on this Mac.",
        origin,digest];
    [alert addButtonWithTitle:@"Cancel"];
    [alert addButtonWithTitle:@"Install and Restart"];
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse answer){
        if (answer!=NSAlertSecondButtonReturn || self.closing || !self.engine.running) {
            reply(@{@"message":@"Update cancelled."},nil);
            return;
        }
        NSBundle *bundle=NSBundle.mainBundle;
        NSTask *helper=[NSTask new];
        helper.executableURL=self.engine.executableURL;
        helper.arguments=@[@"-I",@"-S",@"-B",[bundle.resourcePath stringByAppendingPathComponent:@"app/mac_update.py"],
                           file.path,digest,@(self.engine.processIdentifier).stringValue];
        NSPipe *result=[NSPipe pipe];
        helper.standardOutput=result;
        NSURL *target=bundle.bundleURL;
        self.installing=YES;
        helper.terminationHandler=^(NSTask *task) {
            NSData *data=[result.fileHandleForReading readDataToEndOfFile];
            dispatch_async(dispatch_get_main_queue(), ^{
                if (task.terminationStatus!=0) {
                    self.installing=NO;
                    NSString *reason=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
                    if (!reason.length) reason=@"Update unavailable. Try reopening the app.";
                    reply(@{@"error":reason},nil);
                    if (!self.engine.running)
                        [self displayError:[reason stringByAppendingString:@" Close this window and reopen People Counter."]];
                    return;
                }
                reply(@{@"message":@"Restarting…"},nil);
                [self displayError:@"Update installed. Restarting People Counter…"];
                NSWorkspaceOpenConfiguration *config=NSWorkspaceOpenConfiguration.configuration;
                config.createsNewApplicationInstance=YES;
                config.activates=YES;
                NSMutableDictionary *environment=[NSMutableDictionary dictionary];
                for (NSString *key in @[@"HOME",@"TMPDIR"]) {
                    NSString *value=NSProcessInfo.processInfo.environment[key];
                    if (value) environment[key]=value;
                }
                config.environment=environment;
                [NSWorkspace.sharedWorkspace openApplicationAtURL:target configuration:config
                    completionHandler:^(NSRunningApplication *app,NSError *error){
                        dispatch_async(dispatch_get_main_queue(), ^{
                            self.installing=NO;
                            if (error) [self displayError:@"Update installed. Close this window and open the updated app in Finder. The previous version is in the backup folder."];
                            else [NSApp terminate:nil];
                        });
                    }];
            });
        };
        if (![helper launchAndReturnError:nil]) {
            self.installing=NO;
            reply(@{@"error":@"Unable to start the local update check."},nil);
        }
    }];
}

- (void)github:(NSDictionary *)request reply:(void (^)(id,NSString *))reply {
    NSString *command=request[@"command"], *value=request[@"value"] ?: @"";
    if (self.releaseCheck || ![value isKindOfClass:NSString.class] || value.length>140 ||
        ![@[@"status",@"connect",@"disconnect",@"check",@"install"] containsObject:command]) {
        reply(@{@"error":@"Updater unavailable. Try again."},nil);
        return;
    }
    BOOL install=[command isEqual:@"install"];
    NSString *pattern=install ? @"^[0-9]{1,5}[.][0-9]{1,5}[.][0-9]{1,5}$" : @"^[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+$";
    if (install || [command isEqual:@"connect"]) {
        if ([value rangeOfString:pattern options:NSRegularExpressionSearch].location==NSNotFound) {
            reply(@{@"error":@"Check the repository or version."},nil);
            return;
        }
    } else if (value.length) { reply(nil,@"Unexpected value"); return; }
    NSBundle *bundle=NSBundle.mainBundle;
    NSTask *helper=[NSTask new];
    helper.executableURL=self.engine.executableURL;
    helper.arguments=@[@"-I",@"-S",@"-B",[bundle.resourcePath stringByAppendingPathComponent:@"app/github_updates.py"],
                       install ? @"prepare" : command, [bundle objectForInfoDictionaryKey:@"CFBundleShortVersionString"],value];
    NSPipe *result=[NSPipe pipe];
    helper.standardOutput=result;
    helper.standardError=NSFileHandle.fileHandleWithNullDevice;
    self.releaseCheck=helper;
    helper.terminationHandler=^(NSTask *task) {
        NSData *data=[result.fileHandleForReading readDataToEndOfFile];
        NSString *text=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        NSString *last=[[text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet]
                        componentsSeparatedByString:@"\n"].lastObject;
        NSDictionary *result=last.length ? [NSJSONSerialization JSONObjectWithData:
                          [last dataUsingEncoding:NSUTF8StringEncoding] options:0 error:NULL] : nil;
        dispatch_async(dispatch_get_main_queue(), ^{
            self.releaseCheck=nil;
            if (self.closing || self.installing || task.terminationStatus ||
                ![result isKindOfClass:NSDictionary.class]) {
                reply(@{@"error":@"The update check could not finish."},nil);
            } else if (install && !result[@"error"]) {
                if (![value isEqual:result[@"version"]] || ![result[@"file"] isKindOfClass:NSString.class] ||
                    ![result[@"sha256"] isKindOfClass:NSString.class]) { reply(nil,@"Invalid update"); return; }
                [self installArchive:[NSURL fileURLWithPath:result[@"file"]] checksum:result[@"sha256"]
                    origin:[NSString stringWithFormat:@"GitHub · %@ · %@",result[@"repo"],value] reply:reply];
            } else {
                reply(result,nil);
            }
        });
    };
    if (![helper launchAndReturnError:NULL]) {
        self.releaseCheck=nil;
        reply(@{@"error":@"Could not start the update helper."},nil);
        return;
    }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,1020LL*NSEC_PER_SEC),dispatch_get_main_queue(),^{
        if (helper.running) [helper terminate];
    });
}

- (void)userContentController:(WKUserContentController *)controller
     didReceiveScriptMessage:(WKScriptMessage *)message
                replyHandler:(void (^)(id, NSString *))reply {
    NSString *url=message.frameInfo.request.URL.absoluteString;
    BOOL update=[message.name isEqualToString:@"macUpdate"];
    BOOL staff=[message.name isEqualToString:@"staffReview"];
    if (self.closing || self.installing || self.window.attachedSheet || !self.engine.running ||
        (!update && !staff && ![message.name isEqualToString:@"saveCounts"]) || message.webView!=self.page ||
        !message.frameInfo.isMainFrame || ![message.body isKindOfClass:NSDictionary.class] ||
        !([url isEqualToString:homeURL] || [url isEqualToString:[homeURL stringByAppendingString:@"?mode=booths"]])) {
        reply(nil,@"Unavailable");
        return;
    }
    if (staff) {
        NSDictionary *req=message.body;
        NSString *action=req[@"action"];
        if ([action isEqual:@"backup-folder"]) {
            // The page never names a folder. Only this panel does.
            NSNumber *run=req[@"run"];
            if (![url isEqualToString:[homeURL stringByAppendingString:@"?mode=booths"]] ||
                ![run isKindOfClass:NSNumber.class] || run.longLongValue<1 || run.doubleValue>=9007199254740992.) {
                reply(@NO,nil); return;
            }
            NSOpenPanel *panel=NSOpenPanel.openPanel;
            panel.canChooseFiles=NO;
            panel.canChooseDirectories=YES;
            panel.canCreateDirectories=YES;
            panel.allowsMultipleSelection=NO;
            panel.message=@"Choose where to save backups";
            panel.prompt=@"Save backups here";
            [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result){
                NSString *folder=panel.URL.path;
                if (result!=NSModalResponseOK || !panel.URL.isFileURL || !folder.length || folder.length>1024 ||
                    self.closing || !self.engine.running) { reply(@NO,nil); return; }
                NSMutableData *line=[[NSJSONSerialization dataWithJSONObject:@[@0,@(run.longLongValue),action,folder]
                                                                     options:0 error:nil] mutableCopy];
                [line appendBytes:"\n" length:1];
                reply(@(send(self.channel.fileDescriptor,line.bytes,line.length,MSG_DONTWAIT)==(ssize_t)line.length),nil);
            }];
            return;
        }
        BOOL probe=[action isEqual:@"storage-check"];
        BOOL daily=[action isEqual:@"daily-enable"];
        NSString *digest=req[@"digest"],*prompt=req[@"prompt"];
        if (daily && (![digest isKindOfClass:NSString.class] || digest.length!=64 ||
            [digest rangeOfCharacterFromSet:[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdef"].invertedSet].location!=NSNotFound ||
            ![prompt isKindOfClass:NSString.class] || !prompt.length || prompt.length>330 ||
            [prompt rangeOfString:@"[^ -~\\n]" options:NSRegularExpressionSearch].location!=NSNotFound)) {
            reply(@NO,nil); return;
        }
        BOOL saved=[@[@"show-enroll",@"show-compare",@"show-automatic",@"show-delete"] containsObject:action];
        BOOL remove=[action isEqual:@"show-delete"];
        BOOL enroll=[action isEqual:@"enroll"] || [action isEqual:@"show-enroll"];
        BOOL automatic=[action isEqual:@"automatic"] || [action isEqual:@"show-automatic"];
        NSNumber *hours=req[@"hours"] ?: @2;
        NSNumber *value=req[@"value"];
        if (![url isEqualToString:[homeURL stringByAppendingString:@"?mode=booths"]] ||
            (!daily && !probe && !saved && (![@[@2,@8,@12] containsObject:hours] ||
                         (!enroll && !automatic && ![action isEqual:@"compare"])))) { reply(@NO,nil); return; }
        for (NSString *key in (saved?@[@"slot",@"run",@"revision",@"value"]:@[@"slot",@"run",@"revision"])) {
            NSNumber *n=req[key];
            BOOL zero=((daily || probe || remove) && [key isEqual:@"slot"]) || (remove && [key isEqual:@"value"]);
            if (![n isKindOfClass:NSNumber.class] || CFGetTypeID((__bridge CFTypeRef)n)==CFBooleanGetTypeID()
                || n.longLongValue<(zero?0:1) || n.doubleValue!=n.longLongValue || n.doubleValue>=9007199254740992.) {
                reply(@NO,nil); return;
            }
        }
        if (((daily || probe || remove) && [req[@"slot"] integerValue]!=0) || (saved && !remove &&
            (value.doubleValue<=[NSDate date].timeIntervalSince1970 || value.doubleValue>=274877906944.))) {
            reply(@NO,nil); return;
        }
        NSString *until=saved && !remove?[NSDateFormatter localizedStringFromDate:
            [NSDate dateWithTimeIntervalSince1970:value.doubleValue] dateStyle:NSDateFormatterMediumStyle
            timeStyle:NSDateFormatterShortStyle]:@"";
        NSAlert *alert=[NSAlert new];
        if (probe) {
            alert.messageText=@"Test local Keychain access?";
            alert.informativeText=@"Save, read and remove a temporary generated record. No camera or employee sample is used.";
        } else if (daily) {
            alert.messageText=@"Start cameras, map counting and staff exclusion each scheduled day?";
            alert.informativeText=[prompt stringByAppendingString:@"\n\nThis takes control of the listed cameras now, stops them outside hours and resumes during open hours, even after restart. Saved samples unlock automatically. All faces in view, including visitors, may be compared. Matches change totals and can be wrong. Only enable for a supervised trial with permission from everyone in view."];
        } else if (remove) {
            alert.messageText=value.integerValue?[NSString stringWithFormat:@"Delete sample #%@?",value]:
                @"Delete all saved samples for this show?";
            alert.informativeText=@"Matching will stop. Deleted samples require fresh enrollment. Counts will stay.";
        } else if (enroll) {
            alert.messageText=[NSString stringWithFormat:@"Add a staff face sample from camera #%@?",req[@"slot"]];
            alert.informativeText=saved?[NSString stringWithFormat:@"Confirm one employee is alone and consents to saving their biometric template in the local Mac Keychain until %@.",until]:
                [NSString stringWithFormat:@"Confirm one consenting employee is alone in view. The biometric sample stays in memory for up to %@ hours from first enrollment.",hours];
        } else {
            alert.messageText=automatic?@"Automatically exclude staff from map visitor counts?":@"Start comparing faces on all mapped cameras?";
            alert.informativeText=[NSString stringWithFormat:@"%@All mapped cameras will compare faces, including visitors. Only use with permission from everyone in the trial. %@",
             saved?[NSString stringWithFormat:@"Unlock this show’s samples until %@. ",until]:@"",
             automatic?@"Repeated matches change totals without further prompts. Visitors can be excluded by mistake.":@"Review suggestions manually."];
        }
        [alert addButtonWithTitle:@"Cancel"];
        [alert addButtonWithTitle:probe?@"Run check":daily?@"Enable daily startup":remove?@"Delete":enroll?@"Add sample":automatic?@"Exclude automatically":@"Start review"];
        [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse response){
            if (response!=NSAlertSecondButtonReturn || self.closing || !self.engine.running) { reply(@NO,nil); return; }
            NSMutableArray *packet=[@[req[@"slot"],req[@"run"],req[@"action"],req[@"revision"]] mutableCopy];
            if (daily) [packet addObjectsFromArray:@[digest,prompt]];
            else if (saved) [packet addObject:@(value.longLongValue)];
            else if (enroll) [packet addObject:@(hours.integerValue)];
            NSMutableData *line=[[NSJSONSerialization dataWithJSONObject:packet options:0 error:nil] mutableCopy];
            [line appendBytes:"\n" length:1];
            reply(@(send(self.channel.fileDescriptor,line.bytes,line.length,MSG_DONTWAIT)==(ssize_t)line.length),nil);
        }];
        return;
    }
    if (update) {
        if ([message.body[@"action"] isEqual:@"version"]) {
            reply([NSBundle.mainBundle objectForInfoDictionaryKey:@"CFBundleShortVersionString"],nil);
            return;
        }
        if ([message.body[@"action"] isEqual:@"github"]) {
            [self github:message.body reply:reply];
            return;
        }
        if (self.releaseCheck) { reply(@{@"error":@"Check in progress."},nil); return; }
        NSString *digest=message.body[@"checksum"];
        NSCharacterSet *invalid=[NSCharacterSet characterSetWithCharactersInString:@"0123456789abcdefABCDEF"].invertedSet;
        if (![message.body[@"action"] isEqual:@"install"] || ![digest isKindOfClass:NSString.class] ||
            digest.length!=64 || [digest rangeOfCharacterFromSet:invalid].location!=NSNotFound) {
            reply(@{@"error":@"Enter the trusted 64-character SHA-256 first."},nil);
            return;
        }
        NSOpenPanel *panel=NSOpenPanel.openPanel;
        panel.allowedContentTypes=@[UTTypeZIP];
        panel.canChooseDirectories=NO;
        panel.allowsMultipleSelection=NO;
        panel.title=@"Choose a newer People Counter Mac ZIP";
        [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result){
            if (result!=NSModalResponseOK) reply(@{@"message":@"Update cancelled."},nil);
            else [self installArchive:panel.URL checksum:digest origin:panel.URL.lastPathComponent reply:reply];
        }];
        return;
    }
    NSString *format=message.body[@"format"], *content=message.body[@"content"];
    if (![@[@"csv",@"json",@"pdf",@"xlsx",@"txt"] containsObject:format] || ![content isKindOfClass:NSString.class] ||
        content.length>24000000) {
        reply(nil,@"Invalid report");
        return;
    }
    NSSavePanel *panel=NSSavePanel.savePanel;
    BOOL binary=[format isEqual:@"pdf"] || [format isEqual:@"xlsx"];
    NSData *bytes=binary ? [[NSData alloc] initWithBase64EncodedString:content options:0] : [content dataUsingEncoding:NSUTF8StringEncoding];
    if (!bytes || (binary && (bytes.length<5 || memcmp(bytes.bytes,[format isEqual:@"pdf"]?"%PDF-":"PK",[format isEqual:@"pdf"]?5:2)))) {
        reply(nil,@"Invalid report");
        return;
    }
    panel.allowedContentTypes=@[[UTType typeWithFilenameExtension:format] ?: UTTypeData];
    panel.nameFieldStringValue=[format isEqual:@"txt"]?@"People Counter problem report.txt":[@"people-counts." stringByAppendingString:format];
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result) {
        if (result!=NSModalResponseOK) {
            reply(@NO,nil);
            return;
        }
        if (!panel.URL.isFileURL || ![panel.URL.pathExtension.lowercaseString isEqualToString:format] ||
            ![bytes writeToURL:panel.URL atomically:YES]) {
            reply(nil,@"Save failed");
            return;
        }
        reply(@YES,nil);
    }];
}
- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)action
    decisionHandler:(void (^)(WKNavigationActionPolicy))reply {
    NSString *url = action.request.URL.absoluteString;
    BOOL allowed = self.engine.running && action.targetFrame.isMainFrame &&
        ([url isEqualToString:homeURL] || [url isEqualToString:[homeURL stringByAppendingString:@"?mode=booths"]]);
    reply(allowed ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}

- (void)webView:(WKWebView *)view didFinishNavigation:(WKNavigation *)nav {
    if (self.closing || !self.engine.running) return;
    self.loaded = YES;
    self.message.hidden = YES;
    self.page.hidden = NO;
    [self.window makeFirstResponder:self.page];
    fprintf(stderr,"People Counter: dashboard loaded\n");
}

- (void)webView:(WKWebView *)view didFailProvisionalNavigation:(WKNavigation *)nav withError:(NSError *)error {
    fprintf(stderr,"People Counter: %s (%ld)\n",error.domain.UTF8String,(long)error.code);
    if (error.code != NSURLErrorCancelled)
        [self displayError:@"Could not reach the local counter. Close this window and reopen the app."];
}
- (void)webView:(WKWebView *)view didFailNavigation:(WKNavigation *)nav withError:(NSError *)error {
    [self webView:view didFailProvisionalNavigation:nav withError:error];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)view {
    if (self.engine.running && !self.closing) [view reload];
}
- (void)webView:(WKWebView *)view runJavaScriptConfirmPanelWithMessage:(NSString *)message
    initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(BOOL))reply {
    NSAlert *alert = [NSAlert new];
    alert.messageText = message;
    [alert addButtonWithTitle:[message hasPrefix:@"Remove "]?@"Remove":
        [message hasPrefix:@"Enable "]?@"Enable":[message hasPrefix:@"Disable "]?@"Disable":@"Quit"];
    [alert addButtonWithTitle:@"Cancel"];
    [alert beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse choice) {
        reply(choice == NSAlertFirstButtonReturn);
    }];
}
- (BOOL)applicationShouldHandleReopen:(NSApplication *)sender hasVisibleWindows:(BOOL)visible {
    [self.window deminiaturize:nil];
    [self.window makeKeyAndOrderFront:nil];
    return YES;
}
- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender { return YES; }
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    if (self.installing) return NSTerminateCancel;
    if (self.releaseCheck.running) [self.releaseCheck terminate];
    if (!self.engine.running) return NSTerminateNow;
    self.closing = YES;
    shutdown(self.channel.fileDescriptor,SHUT_WR);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 14*NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (self.engine.running) [self.engine terminate];
    });
    return NSTerminateLater;
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        unsetenv("__PYVENV_LAUNCHER__");
        NSString *root = NSBundle.mainBundle.resourcePath;
        NSString *runtime = [root stringByAppendingPathComponent:@"engine/bin/python3.12"];
        NSMutableArray *args = [@[@"-I", @"-S", @"-B", @"-X", @"utf8",
            [root stringByAppendingPathComponent:@"app/entry.py"]] mutableCopy];
        for (int i=1; i<argc; i++)
            if (strncmp(argv[i], "-psn_", 5)) [args addObject:[NSString stringWithUTF8String:argv[i]]];
        if ([args containsObject:@"--self-test"] || [args containsObject:@"--test-feeds"] || [args containsObject:@"--no-browser"] ||
            [args containsObject:@"--calibrate"] || [args containsObject:@"--help"]) {
            const char *cmd[args.count+2];
            cmd[0] = runtime.fileSystemRepresentation;
            for (NSUInteger i=0; i<args.count; i++) cmd[i+1] = [args[i] UTF8String];
            cmd[args.count+1] = NULL;
            execv(cmd[0], (char *const *)cmd);
            return 1;
        }
        canRecoverEngine=args.count==6;
        [args removeObject:@"--counter-retried"];
        [args addObject:@"--native-window"];
        homeURL=[args containsObject:@"--demo-only"] ? @"http://127.0.0.1:8767/" : @"http://127.0.0.1:8766/";
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        __attribute__((objc_precise_lifetime)) CounterApp *delegate = [CounterApp new];
        delegate.engine = [NSTask new];
        delegate.engine.executableURL = [NSURL fileURLWithPath:runtime];
        delegate.engine.arguments = args;
        NSApp.delegate = delegate;
        [NSApp run];
        return 0;
    }
}
